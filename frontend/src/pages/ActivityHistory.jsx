import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import HRLayout from "../components/HRLayout";
import { getActivityHistory } from "../services/api";
import "./ActivityHistory.css";

const FILTERS = [
    { value: "all", label: "All activity" },
    { value: "applications", label: "Applications" },
    { value: "resumes", label: "Resumes" },
    { value: "interviews", label: "Interviews" },
    { value: "skills", label: "Skills" },
    { value: "jobs", label: "Jobs" },
    { value: "hiring", label: "Hiring" },
];

const CATEGORY_LABELS = {
    applications: "Applications",
    resumes: "Resumes",
    interviews: "Interviews",
    skills: "Skills",
    jobs: "Jobs",
    hiring: "Hiring",
};

const formatDate = (value) => {
    if (!value) return "Date unavailable";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "Date unavailable";
    return date.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
    });
};

function ActivityContent({ events, loading, error, onRefresh, filter, onFilterChange }) {
    const visibleEvents = useMemo(
        () => filter === "all" ? events : events.filter((event) => event.category === filter),
        [events, filter]
    );

    const totals = useMemo(() => ({
        applications: events.filter((event) => event.category === "applications").length,
        resumes: events.filter((event) => event.category === "resumes").length,
        interviews: events.filter((event) => event.category === "interviews").length,
    }), [events]);

    return (
        <main className="activity-page">
            <header className="activity-header">
                <div>
                    <span className="activity-eyebrow">YOUR NEXORA TIMELINE</span>
                    <h2>Activity History</h2>
                    <p>A clear record of the important steps across your Nexora workspace.</p>
                </div>
                <button type="button" className="activity-refresh" onClick={onRefresh} disabled={loading}>
                    {loading ? "Refreshing…" : "Refresh activity"}
                </button>
            </header>

            <section className="activity-summary" aria-label="Activity summary">
                <article className="activity-summary-card">
                    <span>Total events</span>
                    <strong>{events.length}</strong>
                    <small>Recent activity</small>
                </article>
                <article className="activity-summary-card">
                    <span>Applications</span>
                    <strong>{totals.applications}</strong>
                    <small>Submitted or updated</small>
                </article>
                <article className="activity-summary-card">
                    <span>Resumes</span>
                    <strong>{totals.resumes}</strong>
                    <small>Uploaded records</small>
                </article>
                <article className="activity-summary-card">
                    <span>Interviews</span>
                    <strong>{totals.interviews}</strong>
                    <small>Practice sessions</small>
                </article>
            </section>

            <section className="activity-panel">
                <div className="activity-panel-heading">
                    <div>
                        <h3>Recent activity</h3>
                        <p>Your latest actions and updates, newest first.</p>
                    </div>
                    <span className="activity-count">{visibleEvents.length} shown</span>
                </div>

                <div className="activity-filters" aria-label="Filter activity">
                    {FILTERS.map((item) => (
                        <button
                            type="button"
                            key={item.value}
                            className={filter === item.value ? "active" : ""}
                            onClick={() => onFilterChange(item.value)}
                        >
                            {item.label}
                        </button>
                    ))}
                </div>

                {error && <div className="activity-error" role="alert">{error}</div>}

                {loading ? (
                    <div className="activity-empty">Loading your activity…</div>
                ) : visibleEvents.length === 0 ? (
                    <div className="activity-empty">
                        <span className="activity-empty-mark">—</span>
                        <h4>{events.length === 0 ? "No activity yet" : "No matching activity"}</h4>
                        <p>
                            {events.length === 0
                                ? "Your applications, resume uploads and interview milestones will appear here as you use Nexora."
                                : "Try another filter to see more of your timeline."}
                        </p>
                    </div>
                ) : (
                    <div className="activity-timeline">
                        {visibleEvents.map((event) => (
                            <article className="activity-item" key={event.id}>
                                <span className={`activity-marker activity-marker-${event.category || "default"}`} aria-hidden="true" />
                                <div className="activity-card">
                                    <div className="activity-card-top">
                                        <div>
                                            <span className="activity-category">{CATEGORY_LABELS[event.category] || "Activity"}</span>
                                            <h4>{event.title}</h4>
                                        </div>
                                        {event.status && <span className="activity-status">{event.status}</span>}
                                    </div>
                                    <p>{event.description}</p>
                                    {event.metadata?.note && (
                                        <p className="activity-note">Note: {event.metadata.note}</p>
                                    )}
                                    <div className="activity-card-bottom">
                                        <time dateTime={event.occurred_at}>{formatDate(event.occurred_at)}</time>
                                        {event.link && <Link to={event.link}>View details →</Link>}
                                    </div>
                                </div>
                            </article>
                        ))}
                    </div>
                )}
            </section>
            <p className="activity-footnote">Activity is compiled from existing Nexora records. Only activity belonging to your account or your recruiter workspace is shown.</p>
        </main>
    );
}

function ActivityHistory() {
    const [payload, setPayload] = useState({ role: "student", events: [] });
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [filter, setFilter] = useState("all");

    const loadActivity = async () => {
        setLoading(true);
        setError("");
        try {
            const data = await getActivityHistory();
            setPayload({
                role: data?.role || "student",
                events: Array.isArray(data?.events) ? data.events : [],
            });
        } catch (err) {
            setError(err.response?.data?.detail || "Unable to load activity history. Please try again.");
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        loadActivity();
    }, []);

    const content = (
        <ActivityContent
            events={payload.events}
            loading={loading}
            error={error}
            onRefresh={loadActivity}
            filter={filter}
            onFilterChange={setFilter}
        />
    );

    if (payload.role === "recruiter") {
        return (
            <HRLayout title="Activity History" subtitle="A timeline of your jobs, applicants and hiring decisions.">
                {content}
            </HRLayout>
        );
    }

    return content;
}

export default ActivityHistory;
