import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
    getAdminUsers,
    deleteAdminUser,
    getAdminPayments,
    getAdminAnalytics,
    exportAdminReport,
} from "../services/api";
import NexoraBrand from "../components/NexoraBrand";
import AdminAnalytics from "./AdminAnalytics";
import AdminReportingPanel from "./AdminReportingPanel";
function formatAmount(amountPaise, currency = "INR") {
    const amount = Number(amountPaise || 0) / 100;

    try {
        return new Intl.NumberFormat("en-IN", {
            style: "currency",
            currency: currency || "INR",
            maximumFractionDigits: 2,
        }).format(amount);
    } catch {
        return `₹${amount.toFixed(2)}`;
    }
}

function formatDate(value) {
    if (!value) return "—";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "—";

    return date.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
    });
}

function humanize(value) {
    return String(value || "—")
        .replaceAll("_", " ")
        .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function AdminDashboard() {
    const navigate = useNavigate();

    const [users, setUsers] = useState([]);
    const [search, setSearch] = useState("");
    const [loading, setLoading] = useState(true);
    const [deletingId, setDeletingId] = useState(null);
    const [error, setError] = useState("");
    const [success, setSuccess] = useState("");

    const [payments, setPayments] = useState([]);
    const [paymentSearch, setPaymentSearch] = useState("");
    const [paymentSummary, setPaymentSummary] = useState({
        total_payments: 0,
        captured_payments: 0,
        failed_payments: 0,
        captured_amount_paise: 0,
    });
    const [paymentLoading, setPaymentLoading] = useState(true);
    const [paymentError, setPaymentError] = useState("");
    const [analytics, setAnalytics] = useState(null);
    const [analyticsLoading, setAnalyticsLoading] = useState(true);
    const [exportLoading, setExportLoading] = useState("");
    const loadUsers = async () => {
        try {
            setLoading(true);
            setError("");
            const data = await getAdminUsers();
            setUsers(Array.isArray(data) ? data : []);
        } catch (err) {
            setError(
                err.response?.data?.detail ||
                "Unable to load accounts. Please refresh and try again."
            );
        } finally {
            setLoading(false);
        }
    };

    const loadPayments = async () => {
        try {
            setPaymentLoading(true);
            setPaymentError("");
            const data = await getAdminPayments();
            setPayments(Array.isArray(data.payments) ? data.payments : []);
            setPaymentSummary(data.summary || {
                total_payments: 0,
                captured_payments: 0,
                failed_payments: 0,
                captured_amount_paise: 0,
            });
        } catch (err) {
            setPaymentError(
                err.response?.data?.detail ||
                "Unable to load payment records. Please refresh and try again."
            );
        } finally {
            setPaymentLoading(false);
        }
    };

    const loadAnalytics = async () => {
        try {
            setAnalyticsLoading(true);
            const data = await getAdminAnalytics();
            setAnalytics(data);
        } catch (err) {
            setError(
                err.response?.data?.detail ||
                "Unable to load platform analytics. Please refresh and try again."
            );
        } finally {
            setAnalyticsLoading(false);
        }
    };

    useEffect(() => {
        loadUsers();
        loadPayments();
        loadAnalytics();
    }, []);

    const filteredUsers = useMemo(() => {
        const term = search.trim().toLowerCase();
        if (!term) return users;

        return users.filter((user) =>
            [
                user.email,
                user.username,
                user.full_name,
                user.company,
                user.role,
            ]
                .filter(Boolean)
                .some((value) => String(value).toLowerCase().includes(term))
        );
    }, [users, search]);

    const filteredPayments = useMemo(() => {
        const term = paymentSearch.trim().toLowerCase();
        if (!term) return payments;

        return payments.filter((payment) => {
            const customer = payment.customer || {};
            return [
                payment.payment_id,
                payment.invoice_id,
                customer.email,
                customer.username,
                customer.full_name,
                customer.company,
                customer.role,
                payment.plan,
                payment.target_role,
                payment.billing_cycle,
                payment.method,
                payment.status,
            ]
                .filter(Boolean)
                .some((value) => String(value).toLowerCase().includes(term));
        });
    }, [payments, paymentSearch]);

    const handleDelete = async (user) => {
        const confirmed = window.confirm(
            `PERMANENT ACCOUNT DELETION\n\n` +
            `Email: ${user.email}\n` +
            `Role: ${user.role}\n\n` +
            `This permanently deletes this account and its associated ` +
            `profile, education, skills, experience, OTP records and job applications.\n\n` +
            `This action cannot be undone.\n\n` +
            `Delete this account?`
        );

        if (!confirmed) return;

        try {
            setDeletingId(user.id);
            setError("");
            setSuccess("");

            await deleteAdminUser(user.id);

            setUsers((previous) =>
                previous.filter((item) => item.id !== user.id)
            );
            setPayments((previous) =>
                previous.filter((item) => item.customer?.id !== user.id)
            );
            setSuccess(`${user.email} was permanently deleted.`);
            await Promise.all([loadPayments(), loadAnalytics()]);
        } catch (err) {
            setError(
                err.response?.data?.detail ||
                `Could not delete ${user.email}. Please try again.`
            );
        } finally {
            setDeletingId(null);
        }
    };

    const handleExport = async (format) => {
        const selectedFormat = format === "pdf" ? "pdf" : "xlsx";

        try {
            setExportLoading(selectedFormat);
            setError("");

            const blob = await exportAdminReport(selectedFormat);
            const downloadUrl = window.URL.createObjectURL(blob);
            const link = document.createElement("a");

            link.href = downloadUrl;
            link.download = selectedFormat === "pdf"
                ? "nexora-admin-report.pdf"
                : "nexora-admin-report.xlsx";

            document.body.appendChild(link);
            link.click();
            link.remove();
            window.URL.revokeObjectURL(downloadUrl);
        } catch (err) {
            setError(
                err.response?.data?.detail ||
                "Report export failed. Please try again."
            );
        } finally {
            setExportLoading("");
        }
    };

    const handleLogout = () => {
        localStorage.removeItem("access_token");
        localStorage.removeItem("refresh_token");
        localStorage.removeItem("access");
        localStorage.removeItem("refresh");
        navigate("/login", { replace: true });
    };


    const styles = {
        page: {
            minHeight: "100vh",
            background: "#f7f6f0",
            color: "#233c32",
            fontFamily: "Arial, sans-serif",
            padding: "28px",
        },
        container: {
            maxWidth: "1260px",
            margin: "0 auto",
        },
        header: {
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "16px",
            flexWrap: "wrap",
            borderBottom: "1px solid #e4e5dc",
            paddingBottom: "22px",
        },
        button: {
            border: "1px solid #d8ded5",
            background: "#fff",
            color: "#29483a",
            borderRadius: "9px",
            padding: "10px 16px",
            cursor: "pointer",
            fontWeight: 600,
        },
        card: {
            background: "#fff",
            border: "1px solid #e7e8df",
            borderRadius: "15px",
            padding: "22px",
        },
        muted: {
            color: "#7b887f",
            fontSize: "14px",
        },
        tableWrap: {
            overflowX: "auto",
            width: "100%",
        },
        table: {
            width: "100%",
            borderCollapse: "collapse",
            minWidth: "720px",
            textAlign: "left",
        },
        cell: {
            padding: "15px 12px",
            borderBottom: "1px solid #edf0e9",
            fontSize: "14px",
            verticalAlign: "top",
        },
        danger: {
            border: "1px solid #e9c9c4",
            background: "#fff8f6",
            color: "#a33f35",
            borderRadius: "8px",
            padding: "8px 12px",
            cursor: "pointer",
            fontWeight: 600,
        },
        notice: {
            padding: "13px 16px",
            borderRadius: "9px",
            marginBottom: "18px",
            fontSize: "14px",
        },
        search: {
            width: "100%",
            boxSizing: "border-box",
            padding: "13px 15px",
            border: "1px solid #dfe4dc",
            borderRadius: "9px",
            outlineColor: "#718b76",
            marginBottom: "20px",
            fontSize: "14px",
        },
    };

    const summaryCards = [
        ["Payment records", paymentSummary.total_payments || 0],
        ["Captured payments", paymentSummary.captured_payments || 0],
        ["Captured amount", formatAmount(paymentSummary.captured_amount_paise)],
        ["Failed attempts", paymentSummary.failed_payments || 0],
    ];

    return (
        <main style={styles.page}>
            <div style={styles.container}>
                <header style={styles.header}>
                    <div style={{
                        display: "flex",
                        flexDirection: "column",
                        alignItems: "flex-start",
                        gap: "8px",
                    }}>
                        <NexoraBrand size="large" />
                        <p style={{ ...styles.muted, margin: 0 }}>
                            PLATFORM ADMINISTRATION
                        </p>
                    </div>

                    <button style={styles.button} onClick={handleLogout}>
                        Sign out
                    </button>
                </header>

                <section style={{ marginTop: "35px" }}>
                    <p style={{ ...styles.muted, marginBottom: "8px" }}>
                        ADMINISTRATOR WORKSPACE
                    </p>
                    <h2 style={{ fontSize: "28px", margin: "0 0 8px" }}>
                        User Management
                    </h2>
                    <p style={styles.muted}>
                        View and manage registered Nexora platform accounts and customer payments.
                    </p>
                </section>

                {error && (
                    <div
                        role="alert"
                        style={{
                            ...styles.notice,
                            background: "#fff0ee",
                            color: "#a33f35",
                        }}
                    >
                        {error}
                    </div>
                )}

                {success && (
                    <div
                        role="status"
                        style={{
                            ...styles.notice,
                            background: "#edf6ed",
                            color: "#356b45",
                        }}
                    >
                        {success}
                    </div>
                )}

                <AdminAnalytics
                    users={users}
                    paymentSummary={paymentSummary}
                    loading={loading}
                    paymentLoading={paymentLoading}
                />

                <AdminReportingPanel
                    analytics={analytics}
                    loading={analyticsLoading}
                    exportLoading={exportLoading}
                    onExport={handleExport}
                />

                <section style={styles.card}>
                    <div
                        style={{
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            gap: "14px",
                            flexWrap: "wrap",
                            marginBottom: "22px",
                        }}
                    >
                        <div>
                            <h3 style={{ margin: "0 0 6px" }}>
                                Registered Accounts
                            </h3>
                            <p style={{ ...styles.muted, margin: 0 }}>
                                Administrator accounts are excluded from this list.
                            </p>
                        </div>

                        <button
                            style={styles.button}
                            onClick={loadUsers}
                            disabled={loading}
                        >
                            {loading ? "Loading..." : "Refresh"}
                        </button>
                    </div>

                    <input
                        type="search"
                        value={search}
                        onChange={(event) => setSearch(event.target.value)}
                        placeholder="Search by email, name, company or role..."
                        style={styles.search}
                    />

                    {loading ? (
                        <p style={styles.muted}>Loading registered accounts...</p>
                    ) : filteredUsers.length === 0 ? (
                        <p style={styles.muted}>No matching accounts found.</p>
                    ) : (
                        <div style={styles.tableWrap}>
                            <table style={styles.table}>
                                <thead>
                                    <tr style={{ background: "#f7f8f3" }}>
                                        {["Account", "Name", "Role", "Status", "Action"].map((heading) => (
                                            <th
                                                key={heading}
                                                style={{
                                                    ...styles.cell,
                                                    color: "#68786c",
                                                    fontWeight: 600,
                                                }}
                                            >
                                                {heading}
                                            </th>
                                        ))}
                                    </tr>
                                </thead>
                                <tbody>
                                    {filteredUsers.map((user) => (
                                        <tr key={user.id}>
                                            <td style={styles.cell}>
                                                <strong>{user.email || "No email"}</strong>
                                                <div style={styles.muted}>@{user.username}</div>
                                            </td>
                                            <td style={styles.cell}>
                                                {user.full_name || "—"}
                                                {user.company && <div style={styles.muted}>{user.company}</div>}
                                            </td>
                                            <td style={styles.cell}>
                                                <span
                                                    style={{
                                                        display: "inline-block",
                                                        padding: "5px 9px",
                                                        borderRadius: "20px",
                                                        background: user.role === "recruiter" ? "#edf2e8" : "#f0f0e9",
                                                        color: "#405b48",
                                                        fontSize: "12px",
                                                        textTransform: "capitalize",
                                                    }}
                                                >
                                                    {user.role}
                                                </span>
                                            </td>
                                            <td style={styles.cell}>{user.is_active ? "Active" : "Inactive"}</td>
                                            <td style={styles.cell}>
                                                <button
                                                    style={styles.danger}
                                                    onClick={() => handleDelete(user)}
                                                    disabled={deletingId === user.id}
                                                >
                                                    {deletingId === user.id ? "Deleting..." : "Delete"}
                                                </button>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </section>

                <section style={{ ...styles.card, marginTop: "24px" }}>
                    <div
                        style={{
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            gap: "14px",
                            flexWrap: "wrap",
                            marginBottom: "20px",
                        }}
                    >
                        <div>
                            <h3 style={{ margin: "0 0 6px" }}>Customer Payments</h3>
                            <p style={{ ...styles.muted, margin: 0 }}>
                                Razorpay subscription payments linked to Nexora customer accounts.
                            </p>
                        </div>
                        <button
                            style={styles.button}
                            onClick={loadPayments}
                            disabled={paymentLoading}
                        >
                            {paymentLoading ? "Loading..." : "Refresh payments"}
                        </button>
                    </div>

                    {paymentError && (
                        <div
                            role="alert"
                            style={{
                                ...styles.notice,
                                background: "#fff0ee",
                                color: "#a33f35",
                            }}
                        >
                            {paymentError}
                        </div>
                    )}

                    <div
                        style={{
                            display: "grid",
                            gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
                            gap: "12px",
                            marginBottom: "20px",
                        }}
                    >
                        {summaryCards.map(([label, value]) => (
                            <div
                                key={label}
                                style={{
                                    ...styles.card,
                                    padding: "16px",
                                    background: "#fbfcf8",
                                }}
                            >
                                <p style={{ ...styles.muted, margin: "0 0 8px" }}>{label}</p>
                                <strong style={{ fontSize: "22px", color: "#29483a" }}>
                                    {paymentLoading ? "—" : value}
                                </strong>
                            </div>
                        ))}
                    </div>

                    <input
                        type="search"
                        value={paymentSearch}
                        onChange={(event) => setPaymentSearch(event.target.value)}
                        placeholder="Search by customer, email, payment ID, plan or status..."
                        style={styles.search}
                    />

                    {paymentLoading ? (
                        <p style={styles.muted}>Loading customer payments...</p>
                    ) : filteredPayments.length === 0 ? (
                        <div
                            style={{
                                padding: "28px 16px",
                                border: "1px dashed #d8ded5",
                                borderRadius: "10px",
                                textAlign: "center",
                            }}
                        >
                            <strong style={{ color: "#29483a" }}>No payment records found</strong>
                            <p style={{ ...styles.muted, marginBottom: 0 }}>
                                Payments appear here after checkout verification or a verified Razorpay subscription webhook.
                            </p>
                        </div>
                    ) : (
                        <div style={styles.tableWrap}>
                            <table style={{ ...styles.table, minWidth: "1080px" }}>
                                <thead>
                                    <tr style={{ background: "#f7f8f3" }}>
                                        {[
                                            "Payment",
                                            "Customer",
                                            "Account type",
                                            "Plan",
                                            "Amount",
                                            "Method",
                                            "Status",
                                            "Date",
                                        ].map((heading) => (
                                            <th
                                                key={heading}
                                                style={{
                                                    ...styles.cell,
                                                    color: "#68786c",
                                                    fontWeight: 600,
                                                    whiteSpace: "nowrap",
                                                }}
                                            >
                                                {heading}
                                            </th>
                                        ))}
                                    </tr>
                                </thead>
                                <tbody>
                                    {filteredPayments.map((payment) => {
                                        const customer = payment.customer || {};
                                        const normalizedStatus = String(payment.status || "unknown").toLowerCase();
                                        const statusStyle = ["captured", "paid"].includes(normalizedStatus)
                                            ? { background: "#edf6ed", color: "#356b45" }
                                            : normalizedStatus === "failed"
                                                ? { background: "#fff0ee", color: "#a33f35" }
                                                : { background: "#f0f0e9", color: "#586456" };

                                        return (
                                            <tr key={payment.id}>
                                                <td style={styles.cell}>
                                                    <strong>{payment.payment_id || "—"}</strong>
                                                    {payment.invoice_id && (
                                                        <div style={styles.muted}>Invoice: {payment.invoice_id}</div>
                                                    )}
                                                </td>
                                                <td style={styles.cell}>
                                                    <strong>{customer.full_name || customer.username || "—"}</strong>
                                                    <div style={styles.muted}>{customer.email || "No email"}</div>
                                                    {customer.company && <div style={styles.muted}>{customer.company}</div>}
                                                </td>
                                                <td style={{ ...styles.cell, textTransform: "capitalize" }}>
                                                    {customer.role || payment.target_role || "—"}
                                                </td>
                                                <td style={styles.cell}>
                                                    <strong>{humanize(payment.plan)}</strong>
                                                    <div style={styles.muted}>{humanize(payment.billing_cycle)}</div>
                                                </td>
                                                <td style={{ ...styles.cell, whiteSpace: "nowrap", fontWeight: 700 }}>
                                                    {formatAmount(payment.amount_paise, payment.currency)}
                                                </td>
                                                <td style={{ ...styles.cell, textTransform: "capitalize" }}>
                                                    {humanize(payment.method)}
                                                </td>
                                                <td style={styles.cell}>
                                                    <span
                                                        style={{
                                                            ...statusStyle,
                                                            display: "inline-block",
                                                            padding: "5px 9px",
                                                            borderRadius: "20px",
                                                            fontSize: "12px",
                                                            fontWeight: 600,
                                                            textTransform: "capitalize",
                                                        }}
                                                    >
                                                        {humanize(payment.status)}
                                                    </span>
                                                </td>
                                                <td style={{ ...styles.cell, whiteSpace: "nowrap" }}>
                                                    {formatDate(payment.created_at)}
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>
                    )}

                    <p style={{ ...styles.muted, marginTop: "16px", marginBottom: 0 }}>
                        Showing up to 200 recent payment records. Captured amount includes payments currently marked as captured; refunded payments are not counted as captured revenue.
                    </p>
                </section>

                <p
                    style={{
                        ...styles.muted,
                        textAlign: "center",
                        marginTop: "28px",
                    }}
                >
                    Nexora Administration · Secure account and payment management
                </p>
            </div>
        </main>
    );
}

export default AdminDashboard;
