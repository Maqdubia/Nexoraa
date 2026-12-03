import React from "react";

const number = (value) => Number(value || 0).toLocaleString("en-IN");
const money = (paise) => new Intl.NumberFormat("en-IN", {
    style: "currency", currency: "INR", maximumFractionDigits: 0,
}).format(Number(paise || 0) / 100);

function TrendCard({ title, subtitle, rows, valueKey, color, formatter = number }) {
    const max = Math.max(1, ...rows.map((row) => Number(row[valueKey] || 0)));
    return (
        <section style={styles.card}>
            <div style={styles.cardHead}>
                <h3 style={styles.cardTitle}>{title}</h3>
                <p style={styles.sub}>{subtitle}</p>
            </div>
            <div style={styles.bars}>
                {rows.map((row) => {
                    const value = Number(row[valueKey] || 0);
                    const height = value > 0 ? Math.max(7, (value / max) * 128) : 3;
                    return (
                        <div key={row.key} style={styles.barCol} title={`${row.label}: ${formatter(value)}`}>
                            <strong style={styles.barValue}>{formatter(value)}</strong>
                            <div style={styles.barTrack}>
                                <div style={{ ...styles.bar, height: `${height}px`, background: color, opacity: value ? 1 : 0.3 }} />
                            </div>
                            <span style={styles.month}>{row.label.split(" ")[0]}</span>
                        </div>
                    );
                })}
            </div>
        </section>
    );
}

export default function AdminReportingPanel({ analytics, loading, exportLoading, onExport }) {
    const content = analytics?.content || {};
    const accounts = analytics?.accounts || {};
    const revenue = analytics?.revenue || {};
    const trends = analytics?.monthly_trends || [];

    const cards = [
        ["Resumes uploaded", content.total_resumes, "All saved resumes"],
        ["Total jobs", content.total_jobs, `${number(content.published_jobs)} published`],
        ["Job applications", content.total_applications, "Applications submitted"],
        ["Completed interviews", content.completed_interviews, `${number(content.total_interviews)} total sessions`],
        ["Registration growth", `${Number(accounts.growth_percent || 0).toFixed(1)}%`, `${number(accounts.new_this_month)} new this month`],
        ["Captured revenue", money(revenue.captured_amount_paise), `This month: ${money(revenue.current_month_paise)}`],
    ];

    return (
        <section style={styles.section}>
            <div style={styles.headingRow}>
                <div>
                    <p style={styles.eyebrow}>PLATFORM PERFORMANCE</p>
                    <h2 style={styles.heading}>Growth & operational metrics</h2>
                    <p style={styles.description}>Live totals and month-by-month trends from Nexora's stored records.</p>
                </div>
                <div style={styles.actions}>
                    <button style={styles.exportButton} disabled={exportLoading} onClick={() => onExport("xlsx")}>
                        {exportLoading === "xlsx" ? "Preparing Excel…" : "Export Excel"}
                    </button>
                    <button style={styles.exportButton} disabled={exportLoading} onClick={() => onExport("pdf")}>
                        {exportLoading === "pdf" ? "Preparing PDF…" : "Export PDF"}
                    </button>
                </div>
            </div>

            <div style={styles.kpiGrid}>
                {cards.map(([label, value, detail]) => (
                    <article key={label} style={styles.kpi}>
                        <span style={styles.kpiLabel}>{label}</span>
                        <strong style={styles.kpiValue}>{loading ? "—" : (typeof value === "number" ? number(value) : value ?? "—")}</strong>
                        <small style={styles.kpiDetail}>{loading ? "Loading live data…" : detail}</small>
                    </article>
                ))}
            </div>

            <div style={styles.chartGrid}>
                <TrendCard title="Registrations" subtitle="New non-admin accounts · last six months" rows={trends} valueKey="registrations" color="#647f69" />
                <TrendCard title="Resume uploads" subtitle="Resumes uploaded · last six months" rows={trends} valueKey="resumes" color="#c18b63" />
                <TrendCard title="Job applications" subtitle="Applications submitted · last six months" rows={trends} valueKey="applications" color="#8296a6" />
                <TrendCard title="Completed interviews" subtitle="Interviews completed · last six months" rows={trends} valueKey="completed_interviews" color="#8b83a7" />
                <TrendCard title="Captured revenue" subtitle="Captured Razorpay payments · last six months" rows={trends} valueKey="revenue_paise" color="#647f69" formatter={money} />
            </div>
            <p style={styles.note}>Growth compares registrations in the current calendar month with the previous calendar month. Revenue counts payments marked captured only. Admin/superuser accounts are excluded from account totals.</p>
        </section>
    );
}

const styles = {
    section: { margin: "0 0 30px" },
    headingRow: { display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 16, flexWrap: "wrap", margin: "8px 0 18px" },
    eyebrow: { color: "#7b887f", fontSize: 11, fontWeight: 700, letterSpacing: "1.5px", margin: "0 0 7px" },
    heading: { color: "#233c32", fontSize: 23, margin: 0 },
    description: { color: "#7b887f", fontSize: 13, margin: "7px 0 0" },
    actions: { display: "flex", gap: 9, flexWrap: "wrap" },
    exportButton: { border: "1px solid #d8ded5", background: "#fff", color: "#29483a", borderRadius: 9, padding: "10px 15px", cursor: "pointer", fontWeight: 700 },
    kpiGrid: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(165px, 1fr))", gap: 12, marginBottom: 14 },
    kpi: { background: "#fff", border: "1px solid #e7e8df", borderRadius: 13, padding: "16px 18px", display: "flex", flexDirection: "column", gap: 7, minWidth: 0 },
    kpiLabel: { color: "#68786c", fontSize: 12, fontWeight: 700 },
    kpiValue: { color: "#233c32", fontSize: 24, overflowWrap: "anywhere" },
    kpiDetail: { color: "#89938b", fontSize: 11 },
    chartGrid: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 300px), 1fr))", gap: 14 },
    card: { background: "#fff", border: "1px solid #e7e8df", borderRadius: 15, padding: 18, minWidth: 0 },
    cardHead: { marginBottom: 14 },
    cardTitle: { color: "#29483a", fontSize: 15, margin: 0 },
    sub: { color: "#89938b", fontSize: 11, margin: "5px 0 0" },
    bars: { height: 178, display: "grid", gridTemplateColumns: "repeat(6, minmax(0, 1fr))", gap: 8, alignItems: "end" },
    barCol: { display: "flex", minWidth: 0, height: "100%", flexDirection: "column", alignItems: "center", justifyContent: "flex-end", gap: 6 },
    barValue: { minHeight: 13, fontSize: 9, color: "#68786c", maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
    barTrack: { height: 132, width: "100%", display: "flex", alignItems: "flex-end", justifyContent: "center", borderBottom: "1px solid #e9ece5", background: "#f8f9f6" },
    bar: { width: "min(28px, 78%)", borderRadius: "5px 5px 1px 1px", transition: "height 180ms ease" },
    month: { color: "#7b887f", fontSize: 10, whiteSpace: "nowrap" },
    note: { color: "#89938b", fontSize: 10, lineHeight: 1.5, margin: "12px 2px 0" },
};
