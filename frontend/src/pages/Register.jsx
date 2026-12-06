import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { registerUser } from "../services/api";
import GoogleSignInButton from "../components/GoogleSignInButton";
import "./Login.css";

function Register() {
    const navigate = useNavigate();

    const [formData, setFormData] = useState({
        username: "",
        email: "",
        password: "",
        confirm_password: "",
    });

    const [message, setMessage] = useState("");
    const [loading, setLoading] = useState(false);

    const handleGoogleSuccess = (result) => {
        const destination = result.user?.role === "admin"
            ? "/admin/accounts"
            : result.user?.role === "recruiter"
                ? "/hr/dashboard"
                : "/dashboard";

        navigate(destination, { replace: true });
    };

    const handleChange = (event) => {
        setFormData((previous) => ({
            ...previous,
            [event.target.name]: event.target.value,
        }));
    };

    const handleSubmit = async (event) => {
        event.preventDefault();
        setMessage("");

        if (formData.password !== formData.confirm_password) {
            setMessage("Passwords do not match.");
            return;
        }

        if (formData.password.length < 10) {
            setMessage("Password must contain at least 10 characters.");
            return;
        }

        setLoading(true);

        try {
            const response = await registerUser({
                username: formData.username.trim(),
                email: formData.email.trim().toLowerCase(),
                password: formData.password,
            });

            navigate("/verify-email-otp", {
                state: {
                    email: formData.email.trim().toLowerCase(),
                },
            });

            setMessage(response.detail || "Check your email for the OTP.");
        } catch (error) {
            const data = error.response?.data;
            let errorMessage = "Registration failed. Please try again.";

            if (typeof data?.detail === "string") {
                errorMessage = data.detail;
            } else if (data && typeof data === "object") {
                errorMessage = Object.entries(data)
                    .map(([field, errors]) => {
                        const value = Array.isArray(errors)
                            ? errors.join(" ")
                            : String(errors);

                        return `${field}: ${value}`;
                    })
                    .join(" ");
            }

            setMessage(errorMessage);
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="auth-page">
            <div className="auth-card">
                <h1 className="logo">Nexora</h1>
                <p className="subtitle">Create your account</p>

                <form onSubmit={handleSubmit}>
                    <div className="input-group">
                        <label htmlFor="username">Username</label>
                        <input
                            id="username"
                            type="text"
                            name="username"
                            placeholder="Enter username"
                            value={formData.username}
                            onChange={handleChange}
                            autoComplete="username"
                            required
                        />
                    </div>

                    <div className="input-group">
                        <label htmlFor="email">Email</label>
                        <input
                            id="email"
                            type="email"
                            name="email"
                            placeholder="Enter email"
                            value={formData.email}
                            onChange={handleChange}
                            autoComplete="email"
                            required
                        />
                    </div>

                    <div className="input-group">
                        <label htmlFor="password">Password</label>
                        <input
                            id="password"
                            type="password"
                            name="password"
                            placeholder="Create a password"
                            value={formData.password}
                            onChange={handleChange}
                            autoComplete="new-password"
                            minLength={10}
                            required
                        />
                    </div>

                    <div className="input-group">
                        <label htmlFor="confirm_password">
                            Confirm Password
                        </label>
                        <input
                            id="confirm_password"
                            type="password"
                            name="confirm_password"
                            placeholder="Enter password again"
                            value={formData.confirm_password}
                            onChange={handleChange}
                            autoComplete="new-password"
                            minLength={10}
                            required
                        />
                    </div>

                    {message && (
                        <p className="message" role="alert">
                            {message}
                        </p>
                    )}

                    <button
                        type="submit"
                        className="auth-button"
                        disabled={loading}
                    >
                        {loading ? "Registering..." : "Register"}
                    </button>
                </form>

                <div className="divider">
                    <span>or sign up with</span>
                </div>

                <GoogleSignInButton onSuccess={handleGoogleSuccess} />

                <p className="switch-text">
                    Already have an account?
                </p>

                <button
                    type="button"
                    className="secondary-button"
                    onClick={() => navigate("/login")}
                >
                    Login
                </button>
            </div>
        </div>
    );
}

export default Register;
