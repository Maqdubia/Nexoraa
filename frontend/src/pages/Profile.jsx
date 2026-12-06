import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
    getProfile,
    updateProfile,
    deleteMyAccount,
    getEducation,
    getSkills,
    getExperience,
    getResumes,
} from "../services/api";
import "./Profile.css";

const EMPTY_PROFILE = {
    full_name: "",
    phone: "",
    location: "",
    date_of_birth: "",
    bio: "",
};

const MAX_IMAGE_SIZE = 5 * 1024 * 1024;
const ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

function Profile() {
    const navigate = useNavigate();
    const [showDeleteConfirmation, setShowDeleteConfirmation] = useState(false);
    const [deletingAccount, setDeletingAccount] = useState(false);
    const [formData, setFormData] = useState(EMPTY_PROFILE);
    const [profilePicture, setProfilePicture] = useState("");
    const [selectedFile, setSelectedFile] = useState(null);
    const [previewUrl, setPreviewUrl] = useState("");
    const [removePicture, setRemovePicture] = useState(false);
    const [saving, setSaving] = useState(false);
    const [loading, setLoading] = useState(true);
    const [message, setMessage] = useState("");
    const [messageType, setMessageType] = useState("success");
    const fileInputRef = useRef(null);
    const [completionItems, setCompletionItems] = useState({
    education: false,
    skills: false,
    experience: false,
    resume: false,
});
    useEffect(() => {
    let active = true;

    const normalizeList = (data) => {
        if (Array.isArray(data)) return data;
        return Array.isArray(data?.results) ? data.results : [];
    };

    const loadCompletionData = async () => {
        const results = await Promise.allSettled([
            getEducation(),
            getSkills(),
            getExperience(),
            getResumes(),
        ]);

        if (!active) return;

        const hasRecords = (result) =>
            result.status === "fulfilled" &&
            normalizeList(result.value).length > 0;

        setCompletionItems({
            education: hasRecords(results[0]),
            skills: hasRecords(results[1]),
            experience: hasRecords(results[2]),
            resume: hasRecords(results[3]),
        });
    };

    loadCompletionData();

    return () => {
        active = false;
    };
}, []);
    useEffect(() => {
        let active = true;

        const loadProfile = async () => {
            try {
                const data = await getProfile();
                if (!active) return;

                setFormData({
                    full_name: data.full_name || "",
                    phone: data.phone || "",
                    location: data.location || "",
                    date_of_birth: data.date_of_birth || "",
                    bio: data.bio || "",
                });
                setProfilePicture(data.profile_picture || "");
            } catch (error) {
                if (active) {
                    setMessage(
                        error.response?.data?.detail || "Unable to load profile. Please refresh the page."
                    );
                    setMessageType("error");
                }
            } finally {
                if (active) setLoading(false);
            }
        };

        loadProfile();
        return () => { active = false; };
    }, []);

    useEffect(() => {
        if (!selectedFile) {
            setPreviewUrl("");
            return undefined;
        }

        const objectUrl = URL.createObjectURL(selectedFile);
        setPreviewUrl(objectUrl);
        return () => URL.revokeObjectURL(objectUrl);
    }, [selectedFile]);

    const showMessage = (text, type = "success") => {
        setMessage(text);
        setMessageType(type);
    };

    const handleChange = (event) => {
        const { name, value } = event.target;
        setFormData((current) => ({ ...current, [name]: value }));
    };

    const handleFileChange = (event) => {
        const file = event.target.files?.[0];
        if (!file) return;

        if (!ALLOWED_IMAGE_TYPES.includes(file.type)) {
            showMessage("Choose a JPG, PNG or WebP image.", "error");
            event.target.value = "";
            return;
        }

        if (file.size > MAX_IMAGE_SIZE) {
            showMessage("Your profile photo must be 5 MB or smaller.", "error");
            event.target.value = "";
            return;
        }

        setSelectedFile(file);
        setRemovePicture(false);
        showMessage("Photo preview ready. Save your profile to upload it.", "success");
    };

    const handleRemovePicture = () => {
        setSelectedFile(null);
        setRemovePicture(true);
        if (fileInputRef.current) fileInputRef.current.value = "";
        showMessage("Photo removal selected. Save your profile to confirm.", "success");
    };

    const handleSubmit = async (event) => {
        event.preventDefault();
        setSaving(true);
        setMessage("");

        try {
            let payload;

            if (selectedFile) {
                payload = new FormData();
                Object.entries(formData).forEach(([key, value]) => {
                    payload.append(key, value ?? "");
                });
                payload.append("profile_picture", selectedFile);
            } else {
                payload = { ...formData };
                if (removePicture) payload.profile_picture = null;
            }

            const updated = await updateProfile(payload);
            setProfilePicture(updated.profile_picture || "");
            setSelectedFile(null);
            setRemovePicture(false);
            if (fileInputRef.current) fileInputRef.current.value = "";
            showMessage("Profile updated successfully!");
        } catch (error) {
            const detail = error.response?.data?.profile_picture?.[0]
                || error.response?.data?.detail
                || "Profile update failed. Please try again.";
            showMessage(detail, "error");
        } finally {
            setSaving(false);
        }
    };


    const handleDeleteAccount = async () => {
        setDeletingAccount(true);

        try {
            await deleteMyAccount();

            localStorage.removeItem("access_token");
            localStorage.removeItem("refresh_token");
            localStorage.removeItem("access");
            localStorage.removeItem("refresh");

            navigate("/login", { replace: true });
        } catch (error) {
            showMessage(
                error.response?.data?.detail ||
                "Unable to delete your account. Please try again.",
                "error"
            );
            setShowDeleteConfirmation(false);
        } finally {
            setDeletingAccount(false);
        }
    };

    const displayedPicture = previewUrl || (!removePicture ? profilePicture : "");
    const initial = (formData.full_name || "N").trim().charAt(0).toUpperCase() || "N";
    const completionChecks = [
    {
        label: "Full name",
        complete: Boolean(formData.full_name.trim()),
    },
    {
        label: "Phone number",
        complete: Boolean(formData.phone.trim()),
    },
    {
        label: "Location",
        complete: Boolean(formData.location.trim()),
    },
    {
        label: "About me",
        complete: Boolean(formData.bio.trim()),
    },
    {
        label: "Profile picture",
        complete: Boolean(displayedPicture),
    },
    {
        label: "Education",
        complete: completionItems.education,
    },
    {
        label: "Skills",
        complete: completionItems.skills,
    },
    {
        label: "Experience",
        complete: completionItems.experience,
    },
    {
        label: "Resume",
        complete: completionItems.resume,
    },
];

const completedCount = completionChecks.filter(
    (item) => item.complete
).length;

const completionPercentage = Math.round(
    (completedCount / completionChecks.length) * 100
);

const missingItems = completionChecks.filter(
    (item) => !item.complete
);
    return (
        <>
        <div className="profile-page">
            <div className="profile-title">
                <div>
                    <h1>My Profile</h1>
                    <p>Manage your personal information and build your professional profile.</p>
                </div>
                <div className="profile-status">
                    <span className="status-dot" />
                    Profile
                </div>
            </div>

            <div className="profile-card">
                <div className="profile-card-header">
                    <div className="profile-photo-column">
                        <div className="profile-avatar" aria-label="Profile picture preview">
                            {displayedPicture ? (
                                <img src={displayedPicture} alt="Your profile" />
                            ) : (
                                initial
                            )}
                        </div>
                        <div className="profile-photo-actions">
                            <input
                                ref={fileInputRef}
                                className="profile-file-input"
                                type="file"
                                accept="image/jpeg,image/png,image/webp"
                                onChange={handleFileChange}
                                aria-label="Choose profile picture"
                            />
                            <button
                                type="button"
                                className="profile-photo-button"
                                onClick={() => fileInputRef.current?.click()}
                                disabled={saving || loading}
                            >
                                {displayedPicture ? "Change photo" : "Upload photo"}
                            </button>
                            {displayedPicture && (
                                <button
                                    type="button"
                                    className="profile-photo-remove"
                                    onClick={handleRemovePicture}
                                    disabled={saving || loading}
                                >
                                    Remove
                                </button>
                            )}
                        </div>
                        <small className="profile-photo-hint">JPG, PNG or WebP · Max 5 MB</small>
                    </div>

                    <div className="profile-user-info">
                        <h2>{formData.full_name || "Your Name"}</h2>
                        <p>Complete your profile to get better career recommendations.</p>
                    </div>
                </div>
                <div className="profile-completion-card">
    <div className="profile-completion-header">
        <div>
            <h3>Profile Completion</h3>
            <p>
                Complete your profile to improve your career visibility.
            </p>
        </div>

        <strong>{completionPercentage}%</strong>
    </div>

    <div className="profile-completion-track">
        <div
            className="profile-completion-fill"
            style={{ width: `${completionPercentage}%` }}
        />
    </div>

    <p className="profile-completion-count">
        {completedCount} of {completionChecks.length} sections completed
    </p>

    {missingItems.length > 0 ? (
        <p className="profile-completion-missing">
            Still needed: {missingItems.map((item) => item.label).join(", ")}
        </p>
    ) : (
        <p className="profile-completion-success">
            Your profile is complete!
        </p>
    )}
</div>

                {loading ? (
                    <div className="profile-loading">Loading your profile…</div>
                ) : (
                    <form onSubmit={handleSubmit}>
                        <div className="profile-section">
                            <div className="section-heading">
                                <div className="section-icon">👤</div>
                                <div>
                                    <h3>Personal Information</h3>
                                    <p>Add your basic personal details</p>
                                </div>
                            </div>

                            <div className="profile-grid">
                                <div className="profile-input">
                                    <label htmlFor="profile-full-name">Full Name</label>
                                    <input
                                        id="profile-full-name"
                                        type="text"
                                        name="full_name"
                                        placeholder="Enter your full name"
                                        value={formData.full_name}
                                        onChange={handleChange}
                                    />
                                </div>

                                <div className="profile-input">
                                    <label htmlFor="profile-phone">Phone</label>
                                    <input
                                        id="profile-phone"
                                        type="text"
                                        name="phone"
                                        placeholder="Enter your phone number"
                                        value={formData.phone}
                                        onChange={handleChange}
                                    />
                                </div>

                                <div className="profile-input">
                                    <label htmlFor="profile-location">Location</label>
                                    <input
                                        id="profile-location"
                                        type="text"
                                        name="location"
                                        placeholder="City, State"
                                        value={formData.location}
                                        onChange={handleChange}
                                    />
                                </div>

                                <div className="profile-input">
                                    <label htmlFor="profile-dob">Date of Birth</label>
                                    <input
                                        id="profile-dob"
                                        type="date"
                                        name="date_of_birth"
                                        value={formData.date_of_birth}
                                        onChange={handleChange}
                                    />
                                </div>
                            </div>
                        </div>

                        <div className="profile-section">
                            <div className="section-heading">
                                <div className="section-icon">✨</div>
                                <div>
                                    <h3>About Me</h3>
                                    <p>Tell employers about yourself</p>
                                </div>
                            </div>

                            <div className="profile-input">
                                <textarea
                                    name="bio"
                                    placeholder="Tell us about yourself, your career goals, interests and experience..."
                                    value={formData.bio}
                                    onChange={handleChange}
                                    rows="6"
                                />
                                <small>A good summary helps improve your career recommendations.</small>
                            </div>
                        </div>

                        <div className="profile-actions">
                            <button type="submit" className="save-button" disabled={saving || deletingAccount}>
                                {saving ? "Saving…" : "Save Profile"}
                            </button>

                            <button
                                type="button"
                                className="delete-profile-button"
                                onClick={() => setShowDeleteConfirmation(true)}
                                disabled={saving || deletingAccount}
                            >
                                Delete Profile
                            </button>
                        </div>
                    </form>
                )}

                {message && (
                    <div className={`profile-message ${messageType}`} role={messageType === "error" ? "alert" : "status"}>
                        {message}
                    </div>
                )}
            </div>

        </div>

        {showDeleteConfirmation && (
            <div className="profile-delete-overlay" role="presentation">
                <section
                    className="profile-delete-dialog"
                    role="dialog"
                    aria-modal="true"
                    aria-labelledby="delete-profile-title"
                >
                    <h2 id="delete-profile-title">
                        Are you sure you want to delete your profile?
                    </h2>

                    <p>
                        Your Nexora account and profile data will be permanently deleted.
                    </p>

                    <div className="profile-delete-dialog-actions">
                        <button
                            type="button"
                            className="profile-delete-cancel"
                            onClick={() => setShowDeleteConfirmation(false)}
                            disabled={deletingAccount}
                        >
                            Cancel
                        </button>

                        <button
                            type="button"
                            className="profile-delete-confirm"
                            onClick={handleDeleteAccount}
                            disabled={deletingAccount}
                        >
                            {deletingAccount ? "Deleting…" : "Delete"}
                        </button>
                    </div>
                </section>
            </div>
        )}
        </>
    );
}

export default Profile;
