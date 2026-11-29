import difflib
import json
import logging
import os
import random
import re

from django.utils import timezone
from google import genai
from google.genai import types

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Interview, InterviewAnswer
from .serializers import InterviewSerializer


logger = logging.getLogger(__name__)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_INTERVIEW_MODEL", "gemini-3.5-flash-lite")
MAX_AUDIO_BYTES = 12 * 1024 * 1024

ALLOWED_AUDIO_TYPES = {
    "audio/webm",
    "audio/ogg",
    "audio/mp4",
    "audio/mpeg",
    "audio/mp3",
    "audio/wav",
    "audio/aac",
    "audio/flac",
    "audio/opus",
}


def gemini_json_response(prompt, audio_part=None, max_output_tokens=1400):
    """Ask Gemini for JSON, optionally attaching a spoken answer."""
    if not GEMINI_API_KEY:
        raise RuntimeError(
            "GEMINI_API_KEY is not configured in the Render environment."
        )

    client = genai.Client(
        api_key=GEMINI_API_KEY,
        http_options=types.HttpOptions(
            # Keep the full call within the existing Gunicorn worker window.
            timeout=50000,
            retry_options=types.HttpRetryOptions(
                attempts=2,
                initial_delay=1.0,
                max_delay=2.0,
                exp_base=2.0,
                jitter=0.5,
                # Retry standard transient API failures, including 504.
                http_status_codes=[408, 429, 500, 502, 503, 504],
            ),
        ),
    )

    contents = [prompt]
    if audio_part is not None:
        contents.append(audio_part)

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            max_output_tokens=max_output_tokens,
            thinking_config=types.ThinkingConfig(
                thinking_level=types.ThinkingLevel.LOW
            ),
        ),
    )
    raw_text = (response.text or "").strip()
    if not raw_text:
        raise RuntimeError("Gemini returned an empty response.")

    try:
        result = json.loads(raw_text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if not match:
            raise RuntimeError("Gemini returned invalid JSON.")
        result = json.loads(match.group(0))

    if not isinstance(result, dict):
        raise RuntimeError("Gemini returned an unexpected response format.")

    return result


def normalize_question(value):
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def get_database_interview_type(interview_type):
    return {
        "Technical": "Python",
        "HR": "HR",
        "Behavioral": "HR",
    }.get(interview_type, interview_type)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def generate_question(request):
    role = str(request.data.get("role", "")).strip()
    level = str(request.data.get("level", "Fresher")).strip()
    interview_type = str(
        request.data.get("interview_type", "Technical")
    ).strip()
    previous_questions = request.data.get("previous_questions", [])

    if not role:
        return Response(
            {"error": "Please provide a target job role."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if len(role) > 150 or len(level) > 50:
        return Response(
            {"error": "Role or experience level is too long."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if interview_type not in ["Technical", "HR", "Behavioral"]:
        return Response(
            {"error": "Invalid interview type."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not isinstance(previous_questions, list):
        return Response(
            {"error": "previous_questions must be a list."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    database_type = get_database_interview_type(interview_type)

    # Avoid questions answered in earlier sessions of the same interview type.
    saved_questions = list(
        InterviewAnswer.objects.filter(
            interview__user=request.user,
            interview__interview_type=database_type,
        )
        .order_by("-created_at")
        .values_list("question", flat=True)[:40]
    )

    combined_questions = []
    seen = set()
    for item in list(previous_questions) + saved_questions:
        question_text = str(item).strip()
        signature = normalize_question(question_text)
        if question_text and signature and signature not in seen:
            seen.add(signature)
            combined_questions.append(question_text[:500])

    previous_text = "\n".join(
        f"- {question}" for question in combined_questions[:60]
    ) or "No questions have been asked for this practice history yet."

    question_styles = [
        "a practical real-world scenario",
        "a troubleshooting or debugging situation",
        "a fundamentals and concepts question",
        "a design or decision-making question",
        "a comparison or trade-off question",
        "a project-based question",
    ]
    selected_style = random.choice(question_styles)

    base_prompt = f"""
Create one fresh interview question for Nexora.

Role: {role}
Experience level: {level}
Interview type: {interview_type}
Preferred question style for this turn: {selected_style}

Previously asked questions for this practice history:
{previous_text}

Requirements:
- Ask exactly one question.
- Do not repeat, paraphrase, or slightly reword any question in the history.
- Test a different skill, concept, scenario, or decision from the history.
- Keep the difficulty appropriate for the experience level.
- Make the question specific to the target role, not generic.
- Rotate between fundamentals, practical scenarios, debugging, projects,
  trade-offs, and problem-solving.
- Provide one short preparation tip.
- Return a JSON object with exactly these keys: question, tip.
"""

    try:
        result = None
        question = ""

        # Retry once if Gemini returns an exact or near-duplicate question.
        for attempt in range(2):
            prompt = base_prompt
            if attempt == 1:
                prompt += """
The previous generated question was too similar to an earlier question.
Choose a clearly different topic and a meaningfully different scenario.
Do not reuse the same concept with different wording.
"""
            result = gemini_json_response(prompt, max_output_tokens=500)
            candidate = result.get("question")

            if not isinstance(candidate, str) or not candidate.strip():
                continue

            candidate = candidate.strip()
            normalized = normalize_question(candidate)
            duplicate = any(
                normalized == normalize_question(old)
                or difflib.SequenceMatcher(
                    None, normalized, normalize_question(old)
                ).ratio() >= 0.88
                for old in combined_questions
            )

            if not duplicate:
                question = candidate
                break

        if not question:
            return Response(
                {
                    "error": (
                        "Gemini could not create a sufficiently different "
                        "question. Please generate the next question again."
                    )
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        tip = result.get("tip", "")
        return Response({
            "question": question,
            "tip": tip.strip() if isinstance(tip, str) else "",
            "provider": "Gemini",
        })

    except Exception as error:
        logger.exception("Gemini interview question generation failed.")
        return Response(
            {"error": str(error) or "Gemini could not generate a question."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def evaluate_answer(request):
    interview_id = request.data.get("interview_id")
    question = str(request.data.get("question", "")).strip()
    typed_answer = str(request.data.get("answer", "")).strip()

    role = str(request.data.get("role", "Software Developer")).strip()
    level = str(request.data.get("level", "Fresher")).strip()
    interview_type = str(request.data.get("interview_type", "Technical")).strip()
    audio_file = request.FILES.get("audio")

    if not interview_id:
        return Response(
            {"error": "Interview ID is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not question or (not typed_answer and not audio_file):
        return Response(
            {"error": "Provide a typed answer or record a voice answer."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        interview = Interview.objects.get(
            id=interview_id,
            user=request.user,
        )
    except Interview.DoesNotExist:
        return Response(
            {"error": "Interview not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    audio_part = None
    audio_present = audio_file is not None

    if audio_file:
        if audio_file.size > MAX_AUDIO_BYTES:
            return Response(
                {"error": "Audio is too large. Please record a shorter answer."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        mime_type = (
            audio_file.content_type or "audio/webm"
        ).split(";")[0].strip().lower()

        if mime_type not in ALLOWED_AUDIO_TYPES:
            return Response(
                {
                    "error": (
                        "Unsupported audio format. Please use the browser's "
                        "voice recorder and try again."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        audio_bytes = audio_file.read()
        if not audio_bytes:
            return Response(
                {"error": "The voice recording was empty. Please record again."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        audio_part = types.Part.from_bytes(
            data=audio_bytes,
            mime_type=mime_type,
        )

    if audio_present:
        prompt = f"""
You are evaluating a spoken answer in a practice interview.

Role: {role}
Experience level: {level}
Interview type: {interview_type}
Question: {question}

The attached audio is the candidate's spoken answer.

Tasks:
1. Transcribe the spoken answer faithfully in its original language.
   Do not invent missing words. Mark unintelligible portions as [unclear].
2. Evaluate answer substance for correctness, relevance, completeness,
   structure, and use of examples.
3. Assess observable speaking delivery only: intelligibility, pace,
   audible pauses, repeated filler words, and vocal audibility/stability.

Important safeguards:
- The delivery score estimates interview presentation delivery. It is NOT
  a measurement of inner confidence, personality, emotion, honesty,
  intelligence, age, gender, or mental state.
- Do not penalize accent, dialect, language variety, or disability-related
  speech differences.
- Do not claim to know whether the candidate feels confident or nervous.
- If the recording is too short, noisy, or unclear to assess, set
  delivery_score to null and explain that the audio was insufficient.
- Score answer content from 0 to 10.
- If delivery can be assessed, score it from 0 to 10 using only the
  observable delivery indicators above.
- Make feedback constructive and actionable.

Return a JSON object with these keys:
transcript, score, strengths, improvements, sample_answer,
delivery_score, delivery_assessment, delivery_metrics.

delivery_metrics must contain short observations for:
pace, clarity, pauses, filler_words, audibility.
"""
    else:
        prompt = f"""
Evaluate this typed mock-interview answer professionally.

Role: {role}
Experience level: {level}
Interview type: {interview_type}
Question: {question}
Candidate answer: {typed_answer}

Evaluate correctness, relevance, completeness, structure, and examples.
Be fair, constructive, and specific. Score from 0 to 10.

Return a JSON object with these keys:
score, strengths, improvements, sample_answer.
"""

    try:
        result = gemini_json_response(
            prompt,
            audio_part=audio_part,
            max_output_tokens=1400,
        )

        try:
            score = int(round(float(result.get("score", 0))))
        except (TypeError, ValueError):
            raise ValueError("Gemini returned an invalid answer score.")

        score = max(0, min(10, score))
        strengths = result.get("strengths", [])
        improvements = result.get("improvements", [])
        sample_answer = str(result.get("sample_answer", ""))

        if not isinstance(strengths, list):
            strengths = [str(strengths)]
        if not isinstance(improvements, list):
            improvements = [str(improvements)]

        transcript = ""
        delivery_score = None
        delivery_assessment = ""
        delivery_metrics = {}

        if audio_present:
            transcript = str(result.get("transcript", "")).strip()
            if not transcript:
                raise ValueError("Gemini could not transcribe the voice answer.")

            raw_delivery_score = result.get("delivery_score")
            if raw_delivery_score is not None:
                try:
                    delivery_score = max(
                        0, min(10, int(round(float(raw_delivery_score))))
                    )
                except (TypeError, ValueError):
                    delivery_score = None

            delivery_assessment = str(
                result.get("delivery_assessment", "")
            ).strip()
            delivery_metrics = result.get("delivery_metrics", {})
            if not isinstance(delivery_metrics, dict):
                delivery_metrics = {}

        saved_answer = transcript if audio_present else typed_answer
        feedback = (
            "Strengths: "
            + "; ".join(map(str, strengths))
            + "\nImprovements: "
            + "; ".join(map(str, improvements))
        )

        if audio_present:
            delivery_label = (
                f"{delivery_score}/10"
                if delivery_score is not None
                else "Not enough audio to assess"
            )
            feedback += (
                "\nSpeaking delivery estimate: "
                + delivery_label
                + "\nDelivery notes: "
                + (delivery_assessment or "No additional delivery notes.")
            )
            if delivery_metrics:
                feedback += "\nDelivery indicators: " + "; ".join(
                    f"{key.replace('_', ' ').title()}: {value}"
                    for key, value in delivery_metrics.items()
                )

        answer_record = InterviewAnswer.objects.create(
            interview=interview,
            question=question,
            answer=saved_answer,
            score=score,
            feedback=feedback,
        )

        interview.total_score = sum(
            interview.answers.values_list("score", flat=True)
        )

        if interview.answers.count() >= interview.total_questions:
            interview.completed_at = timezone.now()
            interview.save(update_fields=["total_score", "completed_at"])
        else:
            interview.save(update_fields=["total_score"])

        return Response({
            "id": answer_record.id,
            "answer": saved_answer,
            "transcript": transcript,
            "score": score,
            "strengths": strengths,
            "improvements": improvements,
            "sample_answer": sample_answer,
            "delivery_score": delivery_score,
            "delivery_assessment": delivery_assessment,
            "delivery_metrics": delivery_metrics,
            "saved": True,
            "total_score": interview.total_score,
            "answers_saved": interview.answers.count(),
        })

    except RuntimeError as error:
        logger.exception("Gemini interview evaluation failed.")
        return Response(
            {"error": str(error)},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    except (ValueError, TypeError, KeyError) as error:
        logger.exception("Gemini interview evaluation response was invalid.")
        return Response(
            {"error": str(error) or "Could not process the AI evaluation."},
            status=status.HTTP_502_BAD_GATEWAY,
        )
    except Exception:
        logger.exception("Interview evaluation failed.")
        return Response(
            {"error": "Interview evaluation failed. Please try again."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def interview_history(request):
    interviews = Interview.objects.filter(
        user=request.user
    ).order_by("-created_at")

    serializer = InterviewSerializer(interviews, many=True)
    return Response(serializer.data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def start_interview(request):
    interview_type = str(
        request.data.get("interview_type", "Python")
    ).strip()
    total_questions = request.data.get("total_questions", 5)
    allowed_types = ["Python", "React", "SQL", "HR"]

    if interview_type not in allowed_types:
        return Response(
            {"error": "Choose Python, React, SQL, or HR."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        total_questions = int(total_questions)
    except (TypeError, ValueError):
        return Response(
            {"error": "total_questions must be a number."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not 1 <= total_questions <= 20:
        return Response(
            {"error": "Choose between 1 and 20 questions."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    interview = Interview.objects.create(
        user=request.user,
        interview_type=interview_type,
        total_questions=total_questions,
    )

    return Response(
        {
            "id": interview.id,
            "interview_type": interview.interview_type,
            "total_questions": interview.total_questions,
            "message": "Interview started successfully.",
        },
        status=status.HTTP_201_CREATED,
    )
