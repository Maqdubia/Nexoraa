
from django.urls import path

from .views import (
    SupportCategoriesView,
    SupportTicketCreateView,
    ChatbotMessageView,
    ChatbotFeedbackCreateView,
    ChatConversationCreateView,
    ChatConversationMessageView,
)

urlpatterns = [
    path(
        "categories/",
        SupportCategoriesView.as_view(),
        name="support-categories",
    ),
    path(
        "conversations/",
        ChatConversationCreateView.as_view(),
        name="chatbot-conversation-create",
    ),
    path(
        "conversations/<uuid:conversation_id>/messages/",
        ChatConversationMessageView.as_view(),
        name="chatbot-conversation-message",
    ),
    path(
        "chat/",
        ChatbotMessageView.as_view(),
        name="chatbot-message",
    ),
    path(
        "tickets/",
        SupportTicketCreateView.as_view(),
        name="support-ticket-create",
    ),
    path(
        "feedback/",
        ChatbotFeedbackCreateView.as_view(),
        name="chatbot-feedback-create",
    ),
]
