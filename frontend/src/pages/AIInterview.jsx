import { useEffect, useRef, useState } from "react";
import "./AIInterview.css";
import { useNavigate } from "react-router-dom";
const API_BASE = "/api/interviews";
const TOTAL_QUESTIONS = 5;
const MAX_RECORDING_SECONDS = 90;
const MAX_AUDIO_BYTES = 12 * 1024 * 1024;

function getQuestionHistoryKey(role, level, interviewType) {
    const clean = (value) => String(value || "").trim().toLowerCase();
    return `nexora:ai-interview:${clean(role)}:${clean(level)}:${clean(interviewType)}`;
}

function readQuestionHistory(role, level, interviewType) {
    try {
        const key = getQuestionHistoryKey(role, level, interviewType);
        const saved = JSON.parse(localStorage.getItem(key) || "[]");
        return Array.isArray(saved) ? saved.filter(Boolean) : [];
    } catch (error) {
        console.warn("Could not read saved interview question history:", error);
        return [];
    }
}

function saveQuestionHistory(role, level, interviewType, question) {
    try {
        const key = getQuestionHistoryKey(role, level, interviewType);
        const current = readQuestionHistory(role, level, interviewType);
        const normalized = String(question).trim().toLowerCase();
        const updated = [
            String(question).trim(),
            ...current.filter((item) => item.trim().toLowerCase() !== normalized),
        ].slice(0, 80);
        localStorage.setItem(key, JSON.stringify(updated));
    } catch (error) {
        console.warn("Could not save interview question history:", error);
    }
}

function AIInterview() {
    const navigate = useNavigate();
    const [role, setRole] = useState("Python Full Stack Developer");
    const [level, setLevel] = useState("Fresher");
    const [interviewType, setInterviewType] = useState("Technical");

    const [interviewId, setInterviewId] = useState(null);
    const [started, setStarted] = useState(false);
    const [finished, setFinished] = useState(false);
    const [currentQuestion, setCurrentQuestion] = useState(null);
    const [questionNumber, setQuestionNumber] = useState(0);
    const [previousQuestions, setPreviousQuestions] = useState([]);
    const [answer, setAnswer] = useState("");
    const [answers, setAnswers] = useState([]);

    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");

    const [isRecording, setIsRecording] = useState(false);
    const [audioBlob, setAudioBlob] = useState(null);
    const [audioPreviewUrl, setAudioPreviewUrl] = useState("");
    const [voiceError, setVoiceError] = useState("");

    const recorderRef = useRef(null);
    const streamRef = useRef(null);
    const audioChunksRef = useRef([]);
    const recordingTimerRef = useRef(null);
    const audioPreviewUrlRef = useRef("");

   
async function apiRequest(endpoint, body) {
    const isMultipart = body instanceof FormData;

    const clearStoredTokens = () => {
        localStorage.removeItem("access_token");
        localStorage.removeItem("refresh_token");
        localStorage.removeItem("access");
        localStorage.removeItem("refresh");
    };

    const readJson = async (response) =>
        response.json().catch(() => ({}));

    const refreshAccessToken = async () => {
        const refreshToken =
            localStorage.getItem("refresh_token") ||
            localStorage.getItem("refresh");

        if (!refreshToken) {
            clearStoredTokens();
            throw new Error(
                "Your login session has expired. Please log in again."
            );
        }

        const refreshResponse = await fetch("/api/auth/refresh/", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ refresh: refreshToken }),
        });

        const refreshData = await readJson(refreshResponse);

        if (!refreshResponse.ok || !refreshData.access) {
            clearStoredTokens();
            throw new Error(
                "Your login session could not be refreshed. Please log in again."
            );
        }

        localStorage.setItem("access_token", refreshData.access);

        if (refreshData.refresh) {
            localStorage.setItem("refresh_token", refreshData.refresh);
        }

        return refreshData.access;
    };

    const sendRequest = (token) => {
        const headers = {
            Authorization: `Bearer ${token}`,
        };

        if (!isMultipart) {
            headers["Content-Type"] = "application/json";
        }

        return fetch(`${API_BASE}/${endpoint}`, {
            method: "POST",
            headers,
            body: isMultipart ? body : JSON.stringify(body),
        });
    };

    let token =
        localStorage.getItem("access_token") ||
        localStorage.getItem("access");

    if (!token) {
        token = await refreshAccessToken();
    }

    let response = await sendRequest(token);
    let data = await readJson(response);

    // Refresh expired or invalid access tokens, then retry once.
    if (response.status === 401) {
        token = await refreshAccessToken();
        response = await sendRequest(token);
        data = await readJson(response);

        if (response.status === 401) {
            clearStoredTokens();
            throw new Error(
                "Your login session is invalid. Please log in again."
            );
        }
    }

    if (!response.ok) {
        throw new Error(
            data.error ||
            data.detail ||
            `Request failed with status ${response.status}.`
        );
    }

    return data;
}


    function getDatabaseInterviewType() {
        if (interviewType === "Technical") return "Python";
        if (interviewType === "Behavioral") return "HR";
        return interviewType;
    }

    function clearAudioRecording() {
        if (audioPreviewUrlRef.current) {
            URL.revokeObjectURL(audioPreviewUrlRef.current);
        }
        audioPreviewUrlRef.current = "";
        setAudioPreviewUrl("");
        setAudioBlob(null);
    }

    function stopVoiceRecording() {
        if (recordingTimerRef.current) {
            window.clearTimeout(recordingTimerRef.current);
            recordingTimerRef.current = null;
        }

        const recorder = recorderRef.current;
        if (recorder && recorder.state === "recording") {
            recorder.stop();
        }
    }

    async function startVoiceRecording() {
        setVoiceError("");

        if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
            setVoiceError("Voice recording is not supported in this browser. Try the latest Chrome or Opera.");
            return;
        }

        clearAudioRecording();

        try {
            const stream = await navigator.mediaDevices.getUserMedia({
                audio: {
                    echoCancellation: true,
                    noiseSuppression: true,
                    autoGainControl: true,
                },
            });

            streamRef.current = stream;
            audioChunksRef.current = [];

            const supportedTypes = [
                "audio/webm;codecs=opus",
                "audio/ogg;codecs=opus",
                "audio/mp4",
            ];
            const selectedType = supportedTypes.find((type) =>
                MediaRecorder.isTypeSupported(type)
            );

            const recorder = selectedType
                ? new MediaRecorder(stream, { mimeType: selectedType })
                : new MediaRecorder(stream);

            recorderRef.current = recorder;

            recorder.ondataavailable = (event) => {
                if (event.data && event.data.size > 0) {
                    audioChunksRef.current.push(event.data);
                }
            };

            recorder.onerror = () => {
                setVoiceError("The recording failed. Please try recording again.");
                setIsRecording(false);
                stream.getTracks().forEach((track) => track.stop());
                streamRef.current = null;
            };

            recorder.onstop = () => {
                if (recordingTimerRef.current) {
                    window.clearTimeout(recordingTimerRef.current);
                    recordingTimerRef.current = null;
                }

                const fallbackType = audioChunksRef.current[0]?.type || "audio/webm";
                const blob = new Blob(audioChunksRef.current, {
                    type: recorder.mimeType || fallbackType,
                });

                stream.getTracks().forEach((track) => track.stop());
                streamRef.current = null;
                recorderRef.current = null;
                setIsRecording(false);

                if (!blob.size) {
                    setVoiceError("No audio was captured. Please try again.");
                    return;
                }

                if (blob.size > MAX_AUDIO_BYTES) {
                    setVoiceError("This recording is too large. Please record a shorter answer.");
                    return;
                }

                const previewUrl = URL.createObjectURL(blob);
                audioPreviewUrlRef.current = previewUrl;
                setAudioPreviewUrl(previewUrl);
                setAudioBlob(blob);
            };

            recorder.start(250);
            setIsRecording(true);

            recordingTimerRef.current = window.setTimeout(() => {
                const activeRecorder = recorderRef.current;
                if (activeRecorder && activeRecorder.state === "recording") {
                    setVoiceError("Recording stopped at the 90-second limit.");
                    activeRecorder.stop();
                }
            }, MAX_RECORDING_SECONDS * 1000);
        } catch (err) {
            streamRef.current?.getTracks().forEach((track) => track.stop());
            streamRef.current = null;
            setIsRecording(false);

            if (err.name === "NotAllowedError") {
                setVoiceError("Please allow microphone access to record your answer.");
            } else if (err.name === "NotFoundError") {
                setVoiceError("No microphone was found on this device.");
            } else {
                setVoiceError("Could not start the microphone. Please try again.");
            }
        }
    }

    useEffect(() => {
        return () => {
            if (recordingTimerRef.current) {
                window.clearTimeout(recordingTimerRef.current);
            }
            const activeRecorder = recorderRef.current;
            if (activeRecorder && activeRecorder.state === "recording") {
                activeRecorder.onstop = null;
                try {
                    activeRecorder.stop();
                } catch (error) {
                    console.warn("Could not stop interview recording:", error);
                }
            }
            streamRef.current?.getTracks().forEach((track) => track.stop());
            if (audioPreviewUrlRef.current) {
                URL.revokeObjectURL(audioPreviewUrlRef.current);
            }
        };
    }, []);

    async function generateNextQuestion(previous = previousQuestions) {
        const savedQuestions = readQuestionHistory(role, level, interviewType);
        const allPreviousQuestions = [
            ...new Set([...previous, ...savedQuestions].filter(Boolean)),
        ].slice(0, 100);

        const data = await apiRequest("generate-question/", {
            role,
            level,
            interview_type: interviewType,
            previous_questions: allPreviousQuestions,
        });

        if (!data.question) {
            throw new Error("Gemini did not return a question. Please try again.");
        }

        setCurrentQuestion({
            question: data.question,
            tip: data.tip || "",
        });

        setPreviousQuestions((oldQuestions) => [...oldQuestions, data.question]);
        saveQuestionHistory(role, level, interviewType, data.question);
        setAnswer("");
        clearAudioRecording();
        setVoiceError("");
    }

    async function startInterview() {
        setLoading(true);
        setError("");
        clearAudioRecording();
        setVoiceError("");

        try {
            const data = await apiRequest("start/", {
                interview_type: getDatabaseInterviewType(),
                total_questions: TOTAL_QUESTIONS,
            });

            setInterviewId(data.id);
            setQuestionNumber(1);
            setPreviousQuestions([]);
            setAnswers([]);
            setAnswer("");
            setFinished(false);

            await generateNextQuestion([]);
            setStarted(true);
        } catch (err) {
            setError(err.message || "Could not start the interview.");
        } finally {
            setLoading(false);
        }
    }

    async function submitAnswer() {
        if ((!answer.trim() && !audioBlob) || !currentQuestion || loading) {
            return;
        }

        if (isRecording) {
            setVoiceError("Stop the recording before submitting your answer.");
            return;
        }

        setLoading(true);
        setError("");

        const submittedAnswer = answer.trim();
        const payload = {
            interview_id: interviewId,
            role,
            level,
            interview_type: interviewType,
            question: currentQuestion.question,
            answer: submittedAnswer,
        };

        try {
            let evaluation;

            if (audioBlob) {
                const formData = new FormData();
                Object.entries(payload).forEach(([key, value]) => {
                    formData.append(key, String(value));
                });

                const extension = audioBlob.type.includes("ogg")
                    ? "ogg"
                    : audioBlob.type.includes("mp4")
                        ? "mp4"
                        : "webm";

                formData.append("audio", audioBlob, `interview-answer.${extension}`);
                evaluation = await apiRequest("evaluate-answer/", formData);
            } else {
                evaluation = await apiRequest("evaluate-answer/", payload);
            }

            const result = {
                question: currentQuestion.question,
                answer: evaluation.transcript || evaluation.answer || submittedAnswer,
                transcript: evaluation.transcript || "",
                score: Number(evaluation.score ?? 0),
                strengths: Array.isArray(evaluation.strengths)
                    ? evaluation.strengths
                    : [],
                improvements: Array.isArray(evaluation.improvements)
                    ? evaluation.improvements
                    : [],
                sample_answer: evaluation.sample_answer || "",
                delivery_score: evaluation.delivery_score,
                delivery_assessment: evaluation.delivery_assessment || "",
                delivery_metrics: evaluation.delivery_metrics || {},
            };

            const updatedAnswers = [...answers, result];
            setAnswers(updatedAnswers);
            setAnswer("");
            clearAudioRecording();

            if (questionNumber >= TOTAL_QUESTIONS) {
                setFinished(true);
                setStarted(false);
            } else {
                const nextNumber = questionNumber + 1;
                await generateNextQuestion(previousQuestions);
                setQuestionNumber(nextNumber);
            }
        } catch (err) {
            setError(err.message || "Could not evaluate your answer.");
        } finally {
            setLoading(false);
        }
    }

    function restartInterview() {
        if (isRecording) {
            stopVoiceRecording();
        }
        clearAudioRecording();
        setInterviewId(null);
        setStarted(false);
        setFinished(false);
        setCurrentQuestion(null);
        setQuestionNumber(0);
        setPreviousQuestions([]);
        setAnswers([]);
        setAnswer("");
        setError("");
        setVoiceError("");
    }

    const averageScore = answers.length > 0
        ? (
            answers.reduce((total, item) => total + item.score, 0) /
            answers.length
        ).toFixed(1)
        : "0.0";

    return (
        <div className="ai-interview-page">
            <header className="interview-header">
                <div>
                    <span className="interview-eyebrow">NEXORA CAREER PLATFORM</span>
                    <h1>AI Mock Interview</h1>
                    <p>
                        Practice with fresh Gemini-generated questions and receive
                        feedback on your answers and spoken delivery.
                    </p>
                </div>
                <div className="interview-icon">✦</div>
                <button
    type="button"
    className="interview-history-link"
    onClick={() => navigate("/interview-history")}
>
    View Previous Attempts
</button>
            </header>

            {error && (
                <div className="interview-note" role="alert">
                    <strong>Something went wrong</strong>
                    <p>{error}</p>
                  
                </div>
            )}

            {!started && !finished && (
                <section className="interview-setup">
                    <h2>Prepare for your interview</h2>
                    <p className="interview-muted">
                        Choose your preferences to begin an AI-powered session.
                    </p>

                    <div className="interview-form">
                        <label>
                            Target Job Role
                            <input
                                type="text"
                                value={role}
                                onChange={(event) => setRole(event.target.value)}
                                placeholder="e.g. Python Developer"
                            />
                        </label>

                        <label>
                            Experience Level
                            <select value={level} onChange={(event) => setLevel(event.target.value)}>
                                <option value="Fresher">Fresher</option>
                                <option value="Entry Level">Entry Level</option>
                                <option value="Intermediate">Intermediate</option>
                                <option value="Experienced">Experienced</option>
                            </select>
                        </label>

                        <label>
                            Interview Type
                            <select
                                value={interviewType}
                                onChange={(event) => setInterviewType(event.target.value)}
                            >
                                <option value="Technical">Technical</option>
                                <option value="HR">HR</option>
                                <option value="Behavioral">Behavioral</option>
                            </select>
                        </label>
                    </div>

                    <div className="interview-note">
                        <strong>How it works</strong>
                        <p>
                            You will answer {TOTAL_QUESTIONS} questions. Gemini will
                            evaluate your answer content and provide a score,
                            strengths, improvements, and an example answer.
                            Questions already used for this role and level are
                            remembered in this browser to reduce repetition.
                        </p>
                        <p>
                            You can type an answer or record a spoken answer for
                            transcription and speaking-delivery feedback.
                        </p>
                    </div>

                    <button
                        className="interview-primary-button"
                        onClick={startInterview}
                        disabled={!role.trim() || loading}
                    >
                        {loading ? "Preparing interview..." : "Start Interview →"}
                    </button>
                </section>
            )}

            {started && !finished && currentQuestion && (
                <section className="interview-question-card">
                    <div className="question-top">
                        <span>{interviewType} Interview</span>
                        <span>Question {questionNumber} of {TOTAL_QUESTIONS}</span>
                    </div>

                    <div className="question-progress">
                        <div style={{ width: `${(questionNumber / TOTAL_QUESTIONS) * 100}%` }} />
                    </div>

                    <p className="question-role">{role} · {level}</p>
                    <h2>{currentQuestion.question}</h2>

                    {currentQuestion.tip && (
                        <div className="question-tip">
                            <strong>Preparation tip</strong>
                            <p>{currentQuestion.tip}</p>
                        </div>
                    )}

                    <label className="answer-label" htmlFor="interview-answer">
                        Your typed answer (optional when recording)
                    </label>
                    <textarea
                        id="interview-answer"
                        rows="7"
                        value={answer}
                        onChange={(event) => setAnswer(event.target.value)}
                        placeholder="Type your answer here, or use the voice recorder below."
                        disabled={loading}
                    />

                    <div className="voice-answer-panel">
                        <div className="voice-answer-heading">
                            <strong>Or answer with your voice</strong>
                            <span>Up to 90 seconds</span>
                        </div>
                        <p>
                            Gemini will transcribe your answer and assess observable
                            speaking delivery, such as pace, clarity, pauses and filler words.
                        </p>

                        <div className="voice-control-row">
                            <button
                                type="button"
                                className={`voice-record-button ${isRecording ? "is-recording" : ""}`}
                                onClick={isRecording ? stopVoiceRecording : startVoiceRecording}
                                disabled={loading}
                            >
                                {isRecording ? "Stop recording" : "Record voice answer"}
                            </button>
                            {isRecording && <span className="voice-status">Recording… speak clearly.</span>}
                        </div>

                        {voiceError && <p className="voice-error" role="alert">{voiceError}</p>}

                        {audioPreviewUrl && (
                            <div className="voice-preview">
                                <audio controls src={audioPreviewUrl} />
                                <button
                                    type="button"
                                    className="voice-remove-button"
                                    onClick={clearAudioRecording}
                                    disabled={loading}
                                >
                                    Remove recording
                                </button>
                            </div>
                        )}

                        <p className="voice-privacy-note">
                            When submitted, the recording is sent to Gemini for
                            transcription and analysis. Nexora saves the transcript
                            and feedback, not the raw recording file.
                        </p>
                    </div>

                    <div className="question-actions">
                        <button
                            className="interview-secondary-button"
                            onClick={restartInterview}
                            disabled={loading}
                        >
                            End Practice
                        </button>
                        <button
                            className="interview-primary-button"
                            onClick={submitAnswer}
                            disabled={(!answer.trim() && !audioBlob) || loading || isRecording}
                        >
                            {loading
                                ? "Evaluating with Gemini..."
                                : questionNumber === TOTAL_QUESTIONS
                                    ? "Evaluate & Finish"
                                    : "Evaluate & Next →"}
                        </button>
                    </div>
                </section>
            )}

            {finished && (
                <section className="interview-results">
                    <div className="result-icon">✓</div>
                    <h2>Interview Completed!</h2>
                    <p>
                        You completed the {interviewType.toLowerCase()} interview for {role}.
                    </p>

                    <div className="result-summary">
                        <strong>{averageScore}/10</strong>
                        <span>Average answer-content score</span>
                    </div>
                    <div className="result-summary">
                        <strong>{answers.length}</strong>
                        <span>Answers evaluated</span>
                    </div>

                    <h3>Your Feedback</h3>
                    {answers.map((item, index) => (
                        <article className="answer-review" key={index}>
                            <h4>{index + 1}. {item.question}</h4>

                            {item.transcript && <p className="transcript-label">Transcribed from your voice recording</p>}
                            <p><strong>Your answer:</strong> {item.answer}</p>
                            <p><strong>AI answer score:</strong> {item.score}/10</p>

                            {item.strengths.length > 0 && (
                                <>
                                    <h4>Strengths</h4>
                                    <ul>{item.strengths.map((strength, i) => <li key={i}>{strength}</li>)}</ul>
                                </>
                            )}

                            {item.improvements.length > 0 && (
                                <>
                                    <h4>Areas to improve</h4>
                                    <ul>{item.improvements.map((improvement, i) => <li key={i}>{improvement}</li>)}</ul>
                                </>
                            )}

                            {item.sample_answer && (
                                <>
                                    <h4>Example of a stronger answer</h4>
                                    <p>{item.sample_answer}</p>
                                </>
                            )}

                            {item.delivery_score !== null && item.delivery_score !== undefined && (
                                <div className="voice-delivery-result">
                                    <h4>Speaking delivery estimate: {item.delivery_score}/10</h4>
                                    {item.delivery_assessment && <p>{item.delivery_assessment}</p>}
                                    {Object.keys(item.delivery_metrics || {}).length > 0 && (
                                        <ul className="voice-metric-list">
                                            {Object.entries(item.delivery_metrics).map(([key, value]) => (
                                                <li key={key}><strong>{key.replaceAll("_", " ")}:</strong> {String(value)}</li>
                                            ))}
                                        </ul>
                                    )}
                                </div>
                            )}
                        </article>
                    ))}

                    <p className="interview-muted">
                        The speaking-delivery score is an AI estimate based on
                        audible presentation cues. It does not measure a person's
                        internal confidence or emotional state. AI scores are
                        practice feedback, not a guarantee of real interview performance.
                    </p>

                    <button className="interview-primary-button" onClick={restartInterview}>
                        Start Another Interview
                    </button>
                </section>
            )}
        </div>
    );
}

export default AIInterview;
