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


EXPERIENCE_LEVEL_ALIASES = {
    "fresher": "Fresher",
    "entry level": "Entry Level",
    "entry-level": "Entry Level",
    "intermediate": "Intermediate",
    "experienced": "Experienced",
}


EXPERIENCE_LEVEL_PROFILES = {
    "Fresher": {
        "candidate_profile": (
            "A student, recent graduate, or candidate with little or no full-time professional experience. "
            "They may use college assignments, self-learning, internships, hackathons, and personal projects as examples."
        ),
        "difficulty": "Beginner to easy-moderate. Start with fundamentals and build toward a small, familiar application task.",
        "answer_expectations": (
            "Expect clear explanations of core concepts, simple examples, basic code or query reasoning, "
            "and an honest explanation of a college or personal project. Do not expect production ownership or senior-level experience."
        ),
        "out_of_scope": (
            "Do not ask system-design interviews, microservices-versus-monolith trade-offs, distributed systems, "
            "advanced scaling, deep performance tuning, complex security architecture, Kubernetes, or multi-region deployment. "
            "Do not require prior professional production experience."
        ),
        "focus_by_type": {
            "Technical": [
                "Programming-language fundamentals relevant to the role, such as variables, data types, conditions, loops, functions, collections, or basic OOP.",
                "Framework fundamentals relevant to the role, such as Django URLs, views, models and serializers, or React components, props and state.",
                "Basic web and API concepts, such as HTTP methods, JSON, request-response flow, REST endpoints, and how a frontend calls an API.",
                "Database fundamentals, such as tables, primary keys, foreign keys, simple SELECT queries, filtering, sorting, and basic joins.",
                "One small code-reading, output-prediction, validation, or beginner-friendly debugging task.",
                "Explaining a college, internship, hackathon, or personal project and one specific contribution made to it.",
            ],
            "HR": [
                "A concise self-introduction based on education, skills, and genuine project experience.",
                "Why the candidate chose this role and what interests them about the work.",
                "A college, internship, hackathon, or personal project they can explain clearly.",
                "Strengths, an area they are learning, and how they approach learning unfamiliar tools.",
                "Why they are applying for their first professional opportunity and what they hope to learn.",
            ],
            "Behavioral": [
                "Working with classmates or teammates on a college or personal project.",
                "Learning an unfamiliar concept or tool to complete an assignment or project.",
                "Handling a deadline during exams, coursework, an internship, or a project.",
                "Recognizing and correcting a mistake in code or a project.",
                "Receiving feedback and using it to improve a project or skill.",
            ],
        },
    },
    "Entry Level": {
        "candidate_profile": (
            "A candidate beginning their career who understands fundamentals and may have internship, training, or small project experience."
        ),
        "difficulty": "Easy to moderate. Focus on applying fundamentals to common day-to-day tasks with guidance.",
        "answer_expectations": (
            "Expect a practical explanation of how to implement a small feature, connect common components, test basic behavior, or debug a familiar issue."
        ),
        "out_of_scope": (
            "Avoid senior system-design exercises, distributed architecture, multi-region scaling, and assumptions of independent ownership of large production systems."
        ),
        "focus_by_type": {
            "Technical": [
                "Implementing a small role-specific feature using common language or framework fundamentals.",
                "Connecting a frontend form or component to a REST API and handling a successful or failed response.",
                "Performing basic CRUD operations and writing straightforward SQL queries.",
                "Finding and fixing a common beginner-to-junior bug in code, validation, or API handling.",
                "Explaining a project or internship contribution and the steps used to build or test it.",
            ],
            "HR": [
                "Summarizing education, internship or training, projects, and relevant skills.",
                "Explaining interest in the role and readiness to learn in a team.",
                "Describing a project contribution and how the candidate handled a challenge.",
                "Discussing feedback, communication, and collaboration with a team.",
                "Explaining how the candidate prioritizes learning and assigned tasks.",
            ],
            "Behavioral": [
                "Collaborating with a teammate to complete a feature or assignment.",
                "Debugging an issue and explaining the steps taken to resolve it.",
                "Managing competing tasks or a short deadline.",
                "Adapting after receiving feedback on work.",
                "Taking responsibility for a small task from start to finish.",
            ],
        },
    },
    "Intermediate": {
        "candidate_profile": (
            "A developer with practical experience who can independently implement features and troubleshoot common application problems."
        ),
        "difficulty": "Moderate to challenging. Expect applied implementation, debugging, testing, and scoped design decisions.",
        "answer_expectations": (
            "Expect clear implementation steps, justified choices, realistic debugging methods, testing considerations, and awareness of maintainability and performance."
        ),
        "out_of_scope": (
            "Do not assume principal-engineer or enterprise-architect responsibilities unless explicitly relevant to the role."
        ),
        "focus_by_type": {
            "Technical": [
                "Implementing and testing a feature across the main parts of the stack.",
                "Debugging API, database, state-management, or integration issues.",
                "Improving a slow endpoint or frontend flow using appropriate profiling and ordinary optimization techniques.",
                "Choosing a suitable API, data model, authentication, or component approach for a bounded feature.",
                "Explaining maintainability, test coverage, error handling, and deployment considerations for a feature.",
            ],
            "HR": [
                "Describing ownership of a feature and coordination with others.",
                "Handling changing requirements or competing priorities.",
                "Explaining a difficult technical or team challenge and its outcome.",
                "Communicating risks, delays, or implementation trade-offs.",
                "Explaining professional growth and areas of deeper expertise.",
            ],
            "Behavioral": [
                "Resolving a disagreement about an implementation approach.",
                "Taking ownership of a bug or delivery issue.",
                "Prioritizing work when requirements or deadlines change.",
                "Helping a teammate understand or resolve a technical issue.",
                "Learning from a project setback and changing the approach.",
            ],
        },
    },
    "Experienced": {
        "candidate_profile": (
            "An experienced professional expected to make independent engineering decisions and explain their impact."
        ),
        "difficulty": "Challenging. Include architecture, security, reliability, scalability, system trade-offs, and technical leadership where relevant.",
        "answer_expectations": (
            "Expect well-reasoned decisions, alternatives, operational considerations, measurable impact, and lessons from real delivery experience."
        ),
        "out_of_scope": "Do not reduce the interview to definitions only; require applied reasoning appropriate to the role.",
        "focus_by_type": {
            "Technical": [
                "Designing an application or service boundary and explaining architectural trade-offs.",
                "Scaling, reliability, observability, and performance decisions for production systems.",
                "Security, authentication, authorization, and data-protection decisions.",
                "Diagnosing complex cross-service, concurrency, or production incidents.",
                "Technical leadership, maintainability, migration strategy, and engineering standards.",
            ],
            "HR": [
                "Leading teams, mentoring, and managing delivery outcomes.",
                "Handling organizational conflict or difficult stakeholder expectations.",
                "Making high-impact decisions under uncertainty.",
                "Explaining measurable business and technical impact.",
                "Discussing leadership style and strategic career direction.",
            ],
            "Behavioral": [
                "Leading a high-impact project through ambiguity.",
                "Managing a serious production issue or delivery risk.",
                "Resolving conflict between teams or stakeholders.",
                "Coaching others and improving team execution.",
                "Making a difficult decision and explaining its long-term outcome.",
            ],
        },
    },
}


def normalize_experience_level(value):
    key = re.sub(r"\s+", " ", str(value or "").strip().lower())
    return EXPERIENCE_LEVEL_ALIASES.get(key)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def generate_question(request):
    role = str(request.data.get("role", "")).strip()
    raw_level = str(request.data.get("level", "Fresher")).strip()
    level = normalize_experience_level(raw_level)
    interview_type = str(
        request.data.get("interview_type", "Technical")
    ).strip()
    previous_questions = request.data.get("previous_questions", [])

    if not role:
        return Response(
            {"error": "Please provide a target job role."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if len(role) > 150 or len(raw_level) > 50:
        return Response(
            {"error": "Role or experience level is too long."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not level:
        return Response(
            {
                "error": (
                    "Invalid experience level. Choose Fresher, Entry Level, "
                    "Intermediate, or Experienced."
                )
            },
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

    level_profile = EXPERIENCE_LEVEL_PROFILES[level]
    focus_areas = level_profile["focus_by_type"][interview_type]
    selected_focus = random.choice(focus_areas)
    approved_focus_text = "\n".join(
        f"- {focus}" for focus in focus_areas
    )

    base_prompt = f"""
You are Nexora's technical and career interviewer. Generate exactly ONE interview question.

CANDIDATE CONTEXT
Target job role: {role}
Selected experience level: {level}
Interview type: {interview_type}
Candidate profile: {level_profile['candidate_profile']}
Required difficulty: {level_profile['difficulty']}
Expected answer depth: {level_profile['answer_expectations']}

STRICT LEVEL BOUNDARIES
{level_profile['out_of_scope']}
The selected level is a hard constraint, not a loose suggestion. Do not quietly raise the difficulty.
Do not confuse a candidate's job title with years of experience. A Fresher applying for a Full Stack Developer role is still a beginner candidate.

APPROVED FOCUS AREAS FOR THIS LEVEL AND INTERVIEW TYPE
{approved_focus_text}

Preferred focus area for this turn: {selected_focus}
Use the preferred focus area unless the question history clearly shows that the same skill was already tested. If it was already tested, choose a different untested area from the approved list.

Previously asked questions for this practice history:
{previous_text}

QUESTION-WRITING RULES
- Ask one clear, direct question about one main task or concept.
- Make the question specific to the target role and interview type.
- Use plain language that a candidate at the selected level can understand.
- For Fresher, use college, internship, learning, or personal-project contexts; never assume full-time production experience.
- For Fresher, a good question may ask the candidate to define, explain, compare two basic concepts, write a simple query, read a short code example, or describe a project contribution.
- Do not combine several unrelated sub-questions into one long question.
- Do not ask senior-level architecture or scaling questions when the selected level is Fresher or Entry Level.
- Do not ask for an idealized textbook essay. The question should be answerable in roughly 30–90 seconds at Fresher level.
- Avoid repeating or paraphrasing questions from the history. Test a different skill or concept.
- Provide one short, helpful preparation tip. Do not reveal the answer in the tip.
- Return valid JSON with exactly these keys: question, tip.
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
    raw_level = str(request.data.get("level", "Fresher")).strip()
    level = normalize_experience_level(raw_level)
    interview_type = str(request.data.get("interview_type", "Technical")).strip()
    audio_file = request.FILES.get("audio")

    if not interview_id:
        return Response(
            {"error": "Interview ID is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not level:
        return Response(
            {
                "error": (
                    "Invalid experience level. Choose Fresher, Entry Level, "
                    "Intermediate, or Experienced."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not question or (not typed_answer and not audio_file):
        return Response(
            {"error": "Provide a typed answer or record a voice answer."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    level_profile = EXPERIENCE_LEVEL_PROFILES[level]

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

LEVEL-APPROPRIATE CONTENT EVALUATION
Candidate profile: {level_profile['candidate_profile']}
Expected answer depth: {level_profile['answer_expectations']}
- Judge the answer against the selected experience level, not against a senior engineer's answer.
- A Fresher can earn a strong score with an accurate basic explanation and a simple example.
- Do not deduct points because a Fresher does not discuss architecture, scalability, production incidents, or advanced optimization unless the question explicitly and fairly requires it.
- Keep the sample answer realistic for the selected level and role. For a Fresher, use clear fundamentals and a simple example rather than senior-level jargon.

Important safeguards:
- The delivery score estimates interview presentation delivery. It is NOT
  a measurement of inner confidence, personality, emotion, honesty,
  intelligence, age, gender, or mental state.
- Do not penalize accent, dialect, language variety, or disability-related
  speech differences.
- Do not claim to know whether the candidate feels confident or nervous.
- If the recording is too short, noisy, or unclear to assess, set
  delivery_score to null and explain that the audio was insufficient.
- Score answer content from 0 to 10 according to the selected level.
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
Candidate profile: {level_profile['candidate_profile']}
Expected answer depth: {level_profile['answer_expectations']}
- Judge the answer against the selected experience level, not against a senior engineer's answer.
- A Fresher can earn a strong score with an accurate basic explanation and a simple example.
- Do not deduct points because a Fresher does not discuss architecture, scalability, production incidents, or advanced optimization unless the question explicitly and fairly requires it.
- Keep the sample answer realistic for the selected level and role. For a Fresher, use clear fundamentals and a simple example rather than senior-level jargon.
Be fair, constructive, and specific. Score from 0 to 10 according to the selected level.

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
