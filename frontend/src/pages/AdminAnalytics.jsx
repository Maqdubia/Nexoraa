import { useMemo } from "react";

const COLORS = {
    student: "#647f69",
    recruiter: "#c18b63",
    active: "#647f69",
    inactive: "#c56f63",
    captured: "#647f69",
    failed: "#c56f63",
    other: "#c7b78c",
};

function DonutChart({ title, subtitle, segments, total, centerLabel }) {
    let cursor = 0;
    const gradientStops = segments.map((segment) => {
        const start = cursor;
        const portion = total > 0 ? (segment.value / total) * 100 : 0;
        cursor += portion;
        return `${segment.color} ${start}% ${cursor}%`;
    });

    const background = total > 0
        ? `conic-gradient(${gradientStops.join(", ")})`
        : "conic-gradient(#e7ebe4 0% 100%)";

    return (
        <article style={styles.chartCard}>
            <div style={styles.chartHeading}>
                <h3 style={styles.chartTitle}>{title}</h3>
                <p style={styles.chartSubtitle}>{subtitle}</p>
            </div>

            <div style={styles.donutLayout}>
                <div
                    role="img"
                    aria-label={`${title}: ${segments.map((item) => `${item.label} ${item.value}`).join(", ")}. Total ${total}.`}
                    style={{ ...styles.donut, background }}
                >
                    <div style={styles.donutHole}>
                        <strong style={styles.donutTotal}>{total}</strong>
                        <span style={styles.donutCenterLabel}>{centerLabel}</span>
                    </div>
                </div>

                <div style={styles.legend}>
                    {segments.map((segment) => (
                        <div key={segment.label} style={styles.legendRow}>
                            <span
                                aria-hidden="true"
                                style={{
                                    ...styles.legendDot,
                                    background: segment.color,
                                }}
                            />
                            <span style={styles.legendLabel}>{segment.label}</span>
                            <strong style={styles.legendValue}>{segment.value}</strong>
                        </div>
                    ))}
                </div>
            </div>
        </article>
    );
}

function RegistrationChart({ data, loading }) {
    const maxValue = Math.max(1, ...data.map((item) => item.count));

    return (
        <article style={styles.chartCard}>
            <div style={styles.chartHeading}>
                <h3 style={styles.chartTitle}>New registrations</h3>
                <p style={styles.chartSubtitle}>Monthly account registrations · last 6 months</p>
            </div>

            {loading ? (
                <p style={styles.emptyChart}>Loading registration data…</p>
            ) : (
                <div
                    role="img"
                    aria-label={`New registrations over the last six months: ${data.map((item) => `${item.label}: ${item.count}`).join(", ")}`}
                    style={styles.barChart}
                >
                    {data.map((item) => {
                        const height = item.count > 0
                            ? Math.max(8, (item.count / maxValue) * 144)
                            : 3;

                        return (
                            <div key={item.key} style={styles.barColumn}>
                                <strong style={styles.barValue}>{item.count}</strong>
                                <div style={styles.barTrack}>
                                    <div
                                        style={{
                                            ...styles.bar,
                                            height: `${height}px`,
                                            opacity: item.count > 0 ? 1 : 0.35,
                                        }}
                                    />
                                </div>
                                <span style={styles.barLabel}>{item.label}</span>
                            </div>
                        );
                    })}
                </div>
            )}
        </article>
    );
}

function PaymentStatusChart({ summary, loading }) {
    const total = Number(summary?.total_payments || 0);
    const captured = Number(summary?.captured_payments || 0);
    const failed = Number(summary?.failed_payments || 0);
    const other = Math.max(0, total - captured - failed);
    const rows = [
        { label: "Captured", value: captured, color: COLORS.captured },
        { label: "Failed", value: failed, color: COLORS.failed },
        { label: "Other / pending", value: other, color: COLORS.other },
    ];

    return (
        <article style={styles.chartCard}>
            <div style={styles.chartHeading}>
                <h3 style={styles.chartTitle}>Payment status</h3>
                <p style={styles.chartSubtitle}>All payment records reported by the server</p>
            </div>

            {loading ? (
                <p style={styles.emptyChart}>Loading payment data…</p>
            ) : total === 0 ? (
                <p style={styles.emptyChart}>No payment records are available yet.</p>
            ) : (
                <div style={styles.paymentChart}>
                    {rows.map((row) => {
                        const percent = total > 0 ? (row.value / total) * 100 : 0;
                        return (
                            <div key={row.label} style={styles.paymentRow}>
                                <div style={styles.paymentRowTop}>
                                    <span style={styles.paymentLabel}>
                                        <span style={{ ...styles.legendDot, background: row.color }} />
                                        {row.label}
                                    </span>
                                    <strong style={styles.paymentValue}>
                                        {row.value} <small>({percent.toFixed(1)}%)</small>
                                    </strong>
                                </div>
                                <div style={styles.paymentTrack}>
                                    <div
                                        style={{
                                            ...styles.paymentFill,
                                            width: `${percent}%`,
                                            background: row.color,
                                        }}
                                    />
                                </div>
                            </div>
                        );
                    })}
                    <p style={styles.paymentFootnote}>
                        {total.toLocaleString("en-IN")} total payment records
                    </p>
                </div>
            )}
        </article>
    );
}

export default function AdminAnalytics({ users = [], paymentSummary = {}, loading = false, paymentLoading = false }) {
    const accountStats = useMemo(() => {
        const students = users.filter((user) => user.role === "student").length;
        const recruiters = users.filter((user) => user.role === "recruiter").length;
        const active = users.filter((user) => user.is_active).length;
        const inactive = Math.max(0, users.length - active);

        return { total: users.length, students, recruiters, active, inactive };
    }, [users]);

    const registrations = useMemo(() => {
        const now = new Date();
        const months = Array.from({ length: 6 }, (_, index) => {
            const date = new Date(now.getFullYear(), now.getMonth() - (5 - index), 1);
            const year = date.getFullYear();
            const month = date.getMonth();
            return {
                key: `${year}-${String(month + 1).padStart(2, "0")}`,
                label: date.toLocaleDateString("en-IN", { month: "short" }),
                year,
                month,
                count: 0,
            };
        });

        users.forEach((user) => {
            if (!user.date_joined) return;
            const joined = new Date(user.date_joined);
            if (Number.isNaN(joined.getTime())) return;
            const bucket = months.find(
                (item) => item.year === joined.getFullYear() && item.month === joined.getMonth()
            );
            if (bucket) bucket.count += 1;
        });

        return months;
    }, [users]);

    const roleSegments = [
        { label: "Students", value: accountStats.students, color: COLORS.student },
        { label: "Recruiters", value: accountStats.recruiters, color: COLORS.recruiter },
    ];

    const statusSegments = [
        { label: "Active", value: accountStats.active, color: COLORS.active },
        { label: "Inactive", value: accountStats.inactive, color: COLORS.inactive },
    ];

    return (
        <section style={styles.section} aria-labelledby="admin-analytics-title">
            <div style={styles.sectionHeader}>
                <div>
                    <p style={styles.eyebrow}>PLATFORM OVERVIEW</p>
                    <h2 id="admin-analytics-title" style={styles.sectionTitle}>Statistics & analytics</h2>
                    <p style={styles.sectionDescription}>
                        Account composition, registration activity and payment outcomes.
                    </p>
                </div>
                <span style={styles.sectionMeta}>CURRENT SNAPSHOT</span>
            </div>

            <div style={styles.kpiGrid}>
                {[
                    { label: "Total accounts", value: accountStats.total, detail: "Students and recruiters" },
                    { label: "Active accounts", value: accountStats.active, detail: "Currently enabled" },
                    { label: "Inactive accounts", value: accountStats.inactive, detail: "Currently disabled" },
                ].map((item) => (
                    <div key={item.label} style={styles.kpiCard}>
                        <span style={styles.kpiLabel}>{item.label}</span>
                        <strong style={styles.kpiValue}>{loading ? "—" : item.value.toLocaleString("en-IN")}</strong>
                        <span style={styles.kpiDetail}>{item.detail}</span>
                    </div>
                ))}
            </div>

            <div style={styles.chartGrid}>
                <DonutChart
                    title="Account distribution"
                    subtitle="Student and recruiter accounts"
                    segments={roleSegments}
                    total={accountStats.total}
                    centerLabel="Accounts"
                />
                <DonutChart
                    title="Account status"
                    subtitle="Active and inactive accounts"
                    segments={statusSegments}
                    total={accountStats.total}
                    centerLabel="Accounts"
                />
                <RegistrationChart data={registrations} loading={loading} />
                <PaymentStatusChart summary={paymentSummary} loading={paymentLoading} />
            </div>
            <p style={styles.dataNote}>
                Account charts use the registered-account list returned by the Admin API (administrator accounts are excluded). Registration activity is grouped by the account creation date. Payment status uses the aggregate payment summary returned by the server.
            </p>
        </section>
    );
}

const styles = {
    section: {
        margin: "8px 0 28px",
    },
    sectionHeader: {
        display: "flex",
        justifyContent: "space-between",
        alignItems: "flex-end",
        gap: "16px",
        flexWrap: "wrap",
        marginBottom: "18px",
    },
    eyebrow: {
        color: "#7b887f",
        fontSize: "11px",
        fontWeight: 700,
        letterSpacing: "1.5px",
        margin: "0 0 7px",
    },
    sectionTitle: {
        color: "#233c32",
        fontSize: "23px",
        lineHeight: 1.2,
        margin: 0,
    },
    sectionDescription: {
        color: "#7b887f",
        fontSize: "13px",
        margin: "7px 0 0",
    },
    sectionMeta: {
        color: "#647f69",
        fontSize: "10px",
        fontWeight: 700,
        letterSpacing: "1.3px",
        border: "1px solid #dce6da",
        borderRadius: "30px",
        padding: "7px 10px",
        background: "#f1f5ef",
    },
    kpiGrid: {
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
        gap: "12px",
        marginBottom: "14px",
    },
    kpiCard: {
        background: "#fff",
        border: "1px solid #e7e8df",
        borderRadius: "13px",
        padding: "16px 18px",
        display: "flex",
        flexDirection: "column",
        gap: "6px",
    },
    kpiLabel: {
        color: "#68786c",
        fontSize: "12px",
        fontWeight: 600,
    },
    kpiValue: {
        color: "#233c32",
        fontSize: "27px",
        lineHeight: 1.1,
    },
    kpiDetail: {
        color: "#8a948c",
        fontSize: "11px",
    },
    chartGrid: {
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 330px), 1fr))",
        gap: "14px",
    },
    chartCard: {
        minWidth: 0,
        background: "#fff",
        border: "1px solid #e7e8df",
        borderRadius: "15px",
        padding: "19px",
    },
    chartHeading: {
        marginBottom: "18px",
    },
    chartTitle: {
        margin: 0,
        color: "#29483a",
        fontSize: "15px",
        fontWeight: 700,
    },
    chartSubtitle: {
        margin: "5px 0 0",
        color: "#89938b",
        fontSize: "11px",
        lineHeight: 1.4,
    },
    donutLayout: {
        display: "flex",
        alignItems: "center",
        justifyContent: "space-around",
        gap: "16px",
        flexWrap: "wrap",
        minHeight: "164px",
    },
    donut: {
        width: "146px",
        height: "146px",
        borderRadius: "50%",
        display: "grid",
        placeItems: "center",
        flex: "0 0 auto",
    },
    donutHole: {
        width: "91px",
        height: "91px",
        borderRadius: "50%",
        background: "#fff",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        alignItems: "center",
        boxShadow: "0 0 0 1px #f0f1ec",
    },
    donutTotal: {
        color: "#29483a",
        fontSize: "22px",
        lineHeight: 1.1,
    },
    donutCenterLabel: {
        color: "#89938b",
        fontSize: "10px",
        marginTop: "4px",
    },
    legend: {
        display: "flex",
        flexDirection: "column",
        gap: "13px",
        flex: "1 1 110px",
        minWidth: "110px",
    },
    legendRow: {
        display: "grid",
        gridTemplateColumns: "10px 1fr auto",
        alignItems: "center",
        gap: "7px",
    },
    legendDot: {
        display: "inline-block",
        width: "9px",
        height: "9px",
        borderRadius: "50%",
        flex: "0 0 auto",
    },
    legendLabel: {
        color: "#68786c",
        fontSize: "12px",
    },
    legendValue: {
        color: "#29483a",
        fontSize: "13px",
    },
    barChart: {
        height: "192px",
        display: "grid",
        gridTemplateColumns: "repeat(6, minmax(0, 1fr))",
        alignItems: "end",
        gap: "10px",
        paddingTop: "5px",
    },
    barColumn: {
        minWidth: 0,
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "flex-end",
        alignItems: "center",
        gap: "7px",
    },
    barValue: {
        minHeight: "14px",
        color: "#68786c",
        fontSize: "11px",
    },
    barTrack: {
        height: "146px",
        width: "100%",
        display: "flex",
        alignItems: "flex-end",
        justifyContent: "center",
        borderBottom: "1px solid #e9ece5",
        background: "linear-gradient(to top, #f7f8f4 1px, transparent 1px)",
    },
    bar: {
        width: "min(28px, 78%)",
        background: "linear-gradient(180deg, #91a68e 0%, #647f69 100%)",
        borderRadius: "6px 6px 2px 2px",
        transition: "height 180ms ease",
    },
    barLabel: {
        color: "#7b887f",
        fontSize: "11px",
        whiteSpace: "nowrap",
    },
    emptyChart: {
        color: "#89938b",
        fontSize: "12px",
        padding: "45px 8px",
        textAlign: "center",
    },
    paymentChart: {
        display: "flex",
        flexDirection: "column",
        gap: "18px",
        padding: "5px 0",
    },
    paymentRow: {
        display: "flex",
        flexDirection: "column",
        gap: "8px",
    },
    paymentRowTop: {
        display: "flex",
        justifyContent: "space-between",
        gap: "12px",
        alignItems: "center",
    },
    paymentLabel: {
        display: "inline-flex",
        alignItems: "center",
        gap: "8px",
        color: "#68786c",
        fontSize: "12px",
    },
    paymentValue: {
        color: "#29483a",
        fontSize: "12px",
        whiteSpace: "nowrap",
    },
    paymentTrack: {
        height: "9px",
        background: "#eff1ec",
        borderRadius: "20px",
        overflow: "hidden",
    },
    paymentFill: {
        height: "100%",
        borderRadius: "20px",
        minWidth: 0,
    },
    paymentFootnote: {
        margin: "1px 0 0",
        paddingTop: "12px",
        borderTop: "1px solid #edf0e9",
        color: "#89938b",
        fontSize: "11px",
    },
    dataNote: {
        color: "#89938b",
        fontSize: "10px",
        lineHeight: 1.5,
        margin: "12px 2px 0",
    },
};
