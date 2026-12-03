
import logging
import uuid

from django.db import transaction
from rest_framework import status, generics
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny

from .ai_service import get_chatbot_response
from .models import (
    SupportTicket,
    ChatbotFeedback,
    ChatConversation,
    ChatMessage,
)
from .serializers import (
    SupportTicketSerializer,
    ChatbotFeedbackSerializer,
)
from .catalog import SUPPORT_CATEGORIES
from .notifications import notify_ticket_created


def get_conversation_for_request(request, conversation_id):
    """
    Return only a conversation owned by the authenticated user,
    or an anonymous conversation for a guest.
    """
    queryset = ChatConversation.objects.all()

    if request.user.is_authenticated:
        queryset = queryset.filter(user=request.user)
    else:
        queryset = queryset.filter(user__isnull=True)

    return queryset.filter(pk=conversation_id).first()


def get_conversation_owner(request):
    if request.user.is_authenticated:
        user = request.user
        full_name = user.get_full_name().strip()

        return {
            "user": user,
            "customer_name": full_name or user.get_username(),
            "email": getattr(user, "email", "") or "",
        }

    return {
        "user": None,
        "customer_name": "",
        "email": "",
    }


class SupportCategoriesView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            "message": "Select a category to continue.",
            "categories": SUPPORT_CATEGORIES,
        })


class ChatConversationCreateView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        category = request.data.get("category", "")

        valid_categories = dict(SupportTicket.CATEGORY_CHOICES)

        if category and category not in valid_categories:
            return Response(
                {"error": "Invalid support category."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        owner = get_conversation_owner(request)

        conversation = ChatConversation.objects.create(
            **owner,
            category=category,
        )

        return Response(
            {
                "conversation_id": str(conversation.id),
                "status": conversation.status,
                "created_at": conversation.created_at,
            },
            status=status.HTTP_201_CREATED,
        )


class ChatConversationMessageView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, conversation_id):
        conversation = get_conversation_for_request(
            request,
            conversation_id,
        )

        if not conversation:
            return Response(
                {"error": "Conversation not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        content = request.data.get("content", "")
        sender = request.data.get("sender", "user")
        message_type = request.data.get("message_type", "text")

        if not isinstance(content, str) or not content.strip():
            return Response(
                {"error": "Message content is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(content) > 4000:
            return Response(
                {"error": "Message is too long."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # AI responses are created only by the trusted chat endpoint.
        if sender not in ("user", "system"):
            return Response(
                {"error": "Invalid message sender."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(message_type, str) or len(message_type) > 30:
            return Response(
                {"error": "Invalid message type."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            message = ChatMessage.objects.create(
                conversation=conversation,
                sender=sender,
                content=content.strip(),
                message_type=message_type,
            )

            conversation.save(update_fields=["updated_at"])

        return Response(
            {
                "message_id": message.id,
                "conversation_id": str(conversation.id),
                "sender": message.sender,
                "content": message.content,
                "created_at": message.created_at,
            },
            status=status.HTTP_201_CREATED,
        )


class SupportTicketCreateView(generics.CreateAPIView):
    queryset = SupportTicket.objects.all()
    serializer_class = SupportTicketSerializer
    permission_classes = [AllowAny]

    def perform_create(self, serializer):
        user = self.request.user

        if user and user.is_authenticated:
            ticket = serializer.save(user=user)
        else:
            ticket = serializer.save()

        notify_ticket_created(ticket)


class ChatbotFeedbackCreateView(generics.CreateAPIView):
    queryset = ChatbotFeedback.objects.all()
    serializer_class = ChatbotFeedbackSerializer
    permission_classes = [AllowAny]

    def perform_create(self, serializer):
        request = self.request
        conversation = serializer.validated_data["conversation"]

        if request.user.is_authenticated:
            if conversation.user_id != request.user.id:
                raise PermissionDenied(
                    "You cannot submit feedback for another user's conversation."
                )

            serializer.save(user=request.user)
        else:
            if conversation.user_id is not None:
                raise PermissionDenied(
                    "This conversation belongs to a registered user."
                )

            serializer.save(user=None)


class ChatbotMessageView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        message = request.data.get("message", "")
        display_message = request.data.get("display_message", message)
        raw_conversation_id = request.data.get("conversation_id")
        category = request.data.get("category", "")

        if not isinstance(message, str) or not message.strip():
            return Response(
                {"error": "Please enter a message."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(message) > 2000:
            return Response(
                {"error": "Message must be 2000 characters or fewer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(display_message, str) or not display_message.strip():
            return Response(
                {"error": "Display message is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if len(display_message) > 2000:
            return Response(
                {"error": "Display message is too long."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if category and category not in dict(SupportTicket.CATEGORY_CHOICES):
            return Response(
                {"error": "Invalid support category."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        owner = get_conversation_owner(request)

        # Continue an existing conversation only if the requester owns it.
        if raw_conversation_id:
            try:
                conversation_uuid = uuid.UUID(str(raw_conversation_id))
            except (ValueError, TypeError, AttributeError):
                return Response(
                    {"error": "Invalid conversation ID."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            conversation = get_conversation_for_request(
                request,
                conversation_uuid,
            )

            if not conversation:
                return Response(
                    {"error": "Conversation not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
        else:
            conversation = ChatConversation.objects.create(
                **owner,
                category=category,
            )

        # Persist the user's question before contacting Gemini.
        user_message = ChatMessage.objects.create(
            conversation=conversation,
            sender="user",
            content=display_message.strip(),
            message_type="text",
        )

        try:
            reply = get_chatbot_response(message.strip())

            if not isinstance(reply, str) or not reply.strip():
                raise ValueError("The AI returned an empty response.")

            assistant_message = ChatMessage.objects.create(
                conversation=conversation,
                sender="assistant",
                content=reply,
                message_type="ai-reply",
            )

            if category and not conversation.category:
                conversation.category = category

            conversation.save(update_fields=["category", "updated_at"])

            return Response({
                "reply": reply,
                "conversation_id": str(conversation.id),
                "user_message_id": user_message.id,
                "assistant_message_id": assistant_message.id,
            })

        except Exception:
            logging.getLogger(__name__).exception(
                "Nexora chatbot Gemini request failed"
            )

            error_message = (
                "The support assistant is temporarily unavailable. "
                "Please try again or create a support ticket."
            )

            ChatMessage.objects.create(
                conversation=conversation,
                sender="system",
                content=error_message,
                message_type="error",
            )

            conversation.save(update_fields=["updated_at"])

            return Response(
                {
                    "error": error_message,
                    "conversation_id": str(conversation.id),
                    "user_message_id": user_message.id,
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
