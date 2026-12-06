import { useEffect, useState } from "react";
import { getMyApplications } from "../services/api";
import "./MyApplications.css";

const TRACK_STEPS = [
    "Applied",
    "Shortlisted",
    "Under Interview",
    "Selected",
];

function normalizeApplications(data) {
    if (Array.isArray(data)) return data;
    return Array.isArray(data?.results) ? data.results : [];
}

function MyApplications() {
    const [applications, setApplications] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");

    useEffect(() => {
        let active = true;

        const fetchApplications = async () => {
            try {
                const data = await getMyApplications();

                if (active) {
                    setApplications(normalizeApplications(data));
                }
            } catch (err) {
                if (active) {
                    setError(
                        err.response?.data?.detail ||
                        "Unable to load applications. Please log in again."
                    );
                }
            } finally {
                if (active) setLoading(false);
            }
        };

        fetchApplications();

        return () => {
            active = false;
        };
    }, []);

    const counts = {
        total: applications.length,
        applied: applications.filter((item) => item.status === "Applied").length,
        shortlisted: applications.filter((item) => item.status === "Shortlisted").length,
        underInterview: applications.filter((item) => item.status === "Under Interview").length,
        selected: applications.filter((item) => item.status === "Selected").length,
        rejected: applications.filter((item) => item.status === "Rejected").length,
    };

    if (loading) {
        return (
            <div className="applications-container">
                Loading applications...
            </div>
        );
    }

    return (
        <div className="applications-container">
            <h1>My Applications</h1>
            <p>Track your job applications and recruitment progress.</p>

            {error && <p className="error-message">{error}</p>}

            {!error && (
                <>
                    <div className="application-summary-grid">
                        <div className="application-summary-card">
                            <span>Total Applications</span>
                            <strong>{counts.total}</strong>
                        </div>

                        <div className="application-summary-card">
                            <span>Applied</span>
                            <strong>{counts.applied}</strong>
                        </div>

                        <div className="application-summary-card">
                            <span>Shortlisted</span>
                            <strong>{counts.shortlisted}</strong>
                        </div>

                        <div className="application-summary-card">
                            <span>Under Interview</span>
                            <strong>{counts.underInterview}</strong>
                        </div>

                        <div className="application-summary-card">
                            <span>Selected</span>
                            <strong>{counts.selected}</strong>
                        </div>

                        <div className="application-summary-card">
                            <span>Rejected</span>
                            <strong>{counts.rejected}</strong>
                        </div>
                    </div>

                    {applications.length === 0 ? (
                        <div className="empty-applications">
                            <h3>No applications yet</h3>
                            <p>
                                Explore available jobs and apply to start
                                tracking them here.
                            </p>
                        </div>
                    ) : (
                        <div className="applications-list">
                            {applications.map((application) => {
                                const currentStatus =
                                    application.status || "Applied";

                                const isRejected =
                                    currentStatus === "Rejected";

                                const activeIndex =
                                    TRACK_STEPS.indexOf(currentStatus);

                                return (
                                    <div
                                        className="application-card"
                                        key={application.id}
                                    >
                                        <h2>
                                            {application.job_details?.title || "Job"}
                                        </h2>

                                        <p>
                                            <strong>Company:</strong>{" "}
                                            {application.job_details?.company || "Not available"}
                                        </p>

                                        <p>
                                            <strong>Location:</strong>{" "}
                                            {application.job_details?.location || "Not available"}
                                        </p>

                                        <p>
                                            <strong>Applied on:</strong>{" "}
                                            {application.applied_at
                                                ? new Date(
                                                    application.applied_at
                                                ).toLocaleDateString()
                                                : "Not available"}
                                        </p>

                                        <p>
                                            <strong>Current Status:</strong>{" "}
                                            <span
                                                className={`application-status ${currentStatus
                                                    .toLowerCase()
                                                    .replace(/\s+/g, "-")}`}
                                            >
                                                {currentStatus}
                                            </span>
                                        </p>

                                        {isRejected ? (
                                            <div className="application-rejected-note">
                                                Your application is no longer
                                                progressing in this recruitment process.
                                            </div>
                                        ) : (
                                            <div className="application-timeline">
                                                <h3>Application Progress</h3>

                                                <ol>
                                                    {TRACK_STEPS.map((step, index) => {
                                                        const complete =
                                                            activeIndex >= index;

                                                        const active =
                                                            activeIndex === index;

                                                        return (
                                                            <li
                                                                key={step}
                                                                className={[
                                                                    complete ? "complete" : "",
                                                                    active ? "active" : "",
                                                                ].join(" ")}
                                                            >
                                                                <span className="timeline-dot">
                                                                    {complete ? "✓" : index + 1}
                                                                </span>

                                                                <span className="timeline-label">
                                                                    {step}
                                                                </span>
                                                            </li>
                                                        );
                                                    })}
                                                </ol>
                                            </div>
                                        )}

                                        {currentStatus === "Selected" && (
                                            <p className="application-selected-note">
                                                Congratulations! You have been selected.
                                            </p>
                                        )}
                                    </div>
                                );
                            })}
                        </div>
                    )}
                </>
            )}
        </div>
    );
}

export default MyApplications;