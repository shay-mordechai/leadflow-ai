// frontend/app/dashboard/marketing/page.tsx
"use client";

import { useState, useEffect } from "react";
import { Sparkles, BookOpen, RefreshCw, CheckCircle, XCircle, Edit3, Save, Globe, ShieldAlert } from "lucide-react";
import toast from "react-hot-toast";

interface ContentSuggestion {
    id: string;
    title: string;
    source_url: string;
    matched_keyword: string;
    summary_he: string;
    draft_post_he: string;
    relevance_reason: string;
    status: string;
    ingested_document_id?: string;
    created_at?: string;
}

export default function MarketingDashboardPage() {
    const [activeTab, setActiveTab] = useState<"suggestions" | "dna">("suggestions");
    const [isLoading, setIsLoading] = useState(false);
    const [isDiscovering, setIsDiscovering] = useState(false);

    const [brandStyle, setBrandStyle] = useState("");
    const [antiPositioning, setAntiPositioning] = useState("");
    const [contentPillarsInput, setContentPillarsInput] = useState("");
    const [searchKeywordsInput, setSearchKeywordsInput] = useState("");
    const [discoveryEnabled, setDiscoveryEnabled] = useState(false);

    const [suggestions, setSuggestions] = useState<ContentSuggestion[]>([]);
    const [statusFilter, setStatusFilter] = useState<string>("PENDING");
    const [editingPosts, setEditingPosts] = useState<{ [key: string]: string }>({});

    const fetchBrandDna = async () => {
        try {
            const res = await fetch("/api/v1/insights/brand-dna");
            if (res.ok) {
                const data = await res.json();
                setBrandStyle(data.brand_style || "");
                setAntiPositioning(data.anti_positioning || "");
                setContentPillarsInput((data.content_pillars || []).join(", "));
                setSearchKeywordsInput((data.search_keywords || []).join(", "));
                setDiscoveryEnabled(!!data.content_discovery_enabled);
            }
        } catch (error) {
            console.error("Failed to fetch brand DNA", error);
        }
    };

    const fetchSuggestions = async () => {
        try {
            const url = statusFilter ? `/api/v1/insights/content-suggestions?status_filter=${statusFilter}` : "/api/v1/insights/content-suggestions";
            const res = await fetch(url);
            if (res.ok) {
                const data = await res.json();
                setSuggestions(data.suggestions || []);
            }
        } catch (error) {
            console.error("Failed to fetch suggestions", error);
        }
    };

    useEffect(() => {
        fetchBrandDna();
        fetchSuggestions();
    }, [statusFilter]);

    const handleSaveBrandDna = async (e: React.FormEvent) => {
        e.preventDefault();
        setIsLoading(true);

        const payload = {
            brand_style: brandStyle,
            anti_positioning: antiPositioning,
            content_pillars: contentPillarsInput.split(",").map(s => s.trim()).filter(Boolean),
            search_keywords: searchKeywordsInput.split(",").map(s => s.trim()).filter(Boolean),
            content_discovery_enabled: discoveryEnabled,
        };

        try {
            const res = await fetch("/api/v1/insights/brand-dna", {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });

            if (res.ok) {
                toast.success("ה-Brand DNA ומילות המפתח עודכנו בהצלחה! 🎯", {
                    style: { borderRadius: "12px", background: "#1e293b", color: "#fff" },
                });
            } else {
                toast.error("שגיאה בעדכון ה-Brand DNA");
            }
        } catch (error) {
            toast.error("שגיאת תקשורת עם השרת");
        } finally {
            setIsLoading(false);
        }
    };

    const handleTriggerDiscovery = async () => {
        setIsDiscovering(true);
        try {
            const res = await fetch("/api/v1/insights/content-suggestions/discover", {
                method: "POST",
            });
            if (res.ok) {
                toast.success("סריקת תוכן חדשה הופעלה בהצלחה ברקע! תוך מספר רגעים ההצעות יעודכנו.", {
                    icon: "🚀",
                    style: { borderRadius: "12px", background: "#1e293b", color: "#fff" },
                });
                setTimeout(() => fetchSuggestions(), 3000);
            } else {
                const errData = await res.json().catch(() => ({}));
                toast.error(errData.detail || "שגיאה בהפעלת סריקת התוכן. בדוק הגדרות מילות מפתח.");
            }
        } catch (error) {
            toast.error("שגיאת תקשורת עם השרת");
        } finally {
            setIsDiscovering(false);
        }
    };

    const handleDecision = async (id: string, decision: "APPROVE" | "REJECT", editedText?: string) => {
        try {
            const payload: any = {
                decision,
                add_to_rag: decision === "APPROVE",
            };
            if (editedText !== undefined) {
                payload.edited_post_he = editedText;
            }

            const res = await fetch(`/api/v1/insights/content-suggestions/${id}/decision`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });

            if (res.ok) {
                if (decision === "APPROVE") {
                    toast.success("הפוסט אושר בהצלחה ונשמר במאגר ההשראה השיווקי (RAG)! 🎉", {
                        style: { borderRadius: "12px", background: "#065f46", color: "#fff" },
                    });
                } else {
                    toast.success("ההצעה נדחתה.", {
                        style: { borderRadius: "12px", background: "#334155", color: "#fff" },
                    });
                }
                fetchSuggestions();
            } else {
                toast.error("שגיאה בשמירת ההחלטה");
            }
        } catch (error) {
            toast.error("שגיאת תקשורת עם השרת");
        }
    };

    return (
        <div className="p-8 max-w-6xl mx-auto space-y-8 font-sans" dir="rtl">
            <header className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-200 pb-6">
                <div>
                    <h1 className="text-3xl font-black text-slate-800 flex items-center gap-3">
                        <Sparkles className="w-8 h-8 text-indigo-600" />
                        יועץ השיווק והתוכן (Virtual CMO)
                    </h1>
                    <p className="text-slate-500 mt-1">
                        ניהול Brand DNA, גילוי תוכן מבוסס מילות מפתח ואישור פוסטים לאינסטגרם ווואטסאפ.
                    </p>
                </div>
                <div className="flex items-center gap-3">
                    <button
                        onClick={handleTriggerDiscovery}
                        disabled={isDiscovering}
                        className="flex items-center gap-2 bg-indigo-600 hover:bg-indigo-700 text-white px-5 py-2.5 rounded-xl font-bold text-sm shadow-sm transition active:scale-95 disabled:opacity-50"
                    >
                        <RefreshCw className={`w-4 h-4 ${isDiscovering ? "animate-spin" : ""}`} />
                        {isDiscovering ? "סורק את הרשת..." : "הפעל סריקת תוכן כעת"}
                    </button>
                </div>
            </header>

            <div className="flex gap-2 border-b border-slate-200 pb-2">
                <button
                    onClick={() => setActiveTab("suggestions")}
                    className={`px-5 py-2.5 rounded-xl font-bold text-sm transition ${
                        activeTab === "suggestions"
                            ? "bg-indigo-50 text-indigo-700 border border-indigo-200 shadow-sm"
                            : "text-slate-500 hover:bg-slate-50"
                    }`}
                >
                    📥 הצעות תוכן ואישור אנושי (HITL)
                </button>
                <button
                    onClick={() => setActiveTab("dna")}
                    className={`px-5 py-2.5 rounded-xl font-bold text-sm transition ${
                        activeTab === "dna"
                            ? "bg-indigo-50 text-indigo-700 border border-indigo-200 shadow-sm"
                            : "text-slate-500 hover:bg-slate-50"
                    }`}
                >
                    🧬 Brand DNA ומילות מפתח
                </button>
            </div>

            {activeTab === "dna" && (
                <form onSubmit={handleSaveBrandDna} className="space-y-6">
                    <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 space-y-6">
                        <div className="border-b border-slate-100 pb-3">
                            <h2 className="text-lg font-bold text-slate-800">הגדרת DNA מותג (Brand DNA)</h2>
                            <p className="text-xs text-slate-500 mt-0.5">
                                הנתונים הללו משמשים את ה-Virtual CMO לסינון תכנים ברשת ולכתיבת פוסטים מדויקים בטון של העסק שלך.
                            </p>
                        </div>

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                            <div className="space-y-2">
                                <label className="text-xs font-bold text-slate-700">סגנון המותג (Brand Style)</label>
                                <textarea
                                    value={brandStyle}
                                    onChange={(e) => setBrandStyle(e.target.value)}
                                    rows={3}
                                    placeholder="לדוגמה: מקצועי אך בגובה העיניים, מתמקד בתוצאות טבעיות ובריאות העור."
                                    className="w-full p-3 bg-slate-50 rounded-xl border border-slate-200 focus:ring-2 focus:ring-indigo-500 outline-none text-sm"
                                />
                            </div>

                            <div className="space-y-2">
                                <label className="text-xs font-bold text-slate-700 flex items-center gap-1.5 text-rose-700">
                                    <ShieldAlert className="w-4 h-4" />
                                    אנטי-פוזישנינג (מה לא לומר / ממה להימנע)
                                </label>
                                <textarea
                                    value={antiPositioning}
                                    onChange={(e) => setAntiPositioning(e.target.value)}
                                    rows={3}
                                    placeholder="לדוגמה: להימנע מטרנדים קיצוניים, מבצעים אגרסיביים או הבטחות לתוצאות קסם."
                                    className="w-full p-3 bg-slate-50 rounded-xl border border-rose-200 focus:ring-2 focus:ring-rose-500 outline-none text-sm"
                                />
                            </div>
                        </div>

                        <div className="space-y-2">
                            <label className="text-xs font-bold text-slate-700">עמודי תוכן מרכזיים (Content Pillars, מופרדים בפסיקים)</label>
                            <input
                                type="text"
                                value={contentPillarsInput}
                                onChange={(e) => setContentPillarsInput(e.target.value)}
                                placeholder="לדוגמה: טיפוח עור טבעי, שאלות נפוצות של כלות, שגרת בוקר נכונה"
                                className="w-full p-3 bg-slate-50 rounded-xl border border-slate-200 focus:ring-2 focus:ring-indigo-500 outline-none text-sm"
                            />
                        </div>

                        <div className="space-y-2">
                            <label className="text-xs font-bold text-slate-700">מילות מפתח לחיפוש ברשת (Search Keywords, מופרדות בפסיקים)</label>
                            <input
                                type="text"
                                value={searchKeywordsInput}
                                onChange={(e) => setSearchKeywordsInput(e.target.value)}
                                placeholder="לדוגמה: איפור טבעי לכלות, טיפוח עור בחורף, natural bridal skin prep"
                                className="w-full p-3 bg-slate-50 rounded-xl border border-slate-200 focus:ring-2 focus:ring-indigo-500 outline-none text-sm"
                            />
                        </div>

                        <div className="flex items-center gap-3 pt-2 border-t border-slate-100">
                            <input
                                type="checkbox"
                                id="discovery_enabled"
                                checked={discoveryEnabled}
                                onChange={(e) => setDiscoveryEnabled(e.target.checked)}
                                className="w-5 h-5 text-indigo-600 rounded border-slate-300 focus:ring-indigo-500"
                            />
                            <label htmlFor="discovery_enabled" className="text-sm font-bold text-slate-800 cursor-pointer">
                                הפעל סריקת תוכן שבועית אוטומטית (כחלק ממשימות הרקע של ה-CMO)
                            </label>
                        </div>

                        <div className="flex justify-end pt-4">
                            <button
                                type="submit"
                                disabled={isLoading}
                                className="flex items-center gap-2 bg-slate-900 hover:bg-slate-800 text-white px-6 py-3 rounded-xl font-bold text-sm transition shadow-sm active:scale-95 disabled:opacity-50"
                            >
                                <Save className="w-4 h-4" />
                                {isLoading ? "שומר..." : "שמור הגדרות Brand DNA"}
                            </button>
                        </div>
                    </div>
                </form>
            )}

            {activeTab === "suggestions" && (
                <div className="space-y-6">
                    <div className="flex items-center justify-between bg-white p-4 rounded-2xl shadow-sm border border-slate-200">
                        <div className="flex items-center gap-2">
                            <span className="text-xs font-bold text-slate-500 ml-2">סינון לפי סטטוס:</span>
                            {[
                                { key: "PENDING", label: "ממתינים לאישור (PENDING)" },
                                { key: "APPROVED", label: "מאושרים (APPROVED)" },
                                { key: "REJECTED", label: "נדחו (REJECTED)" },
                                { key: "", label: "הכל" },
                            ].map((tab) => (
                                <button
                                    key={tab.key}
                                    onClick={() => setStatusFilter(tab.key)}
                                    className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                                        statusFilter === tab.key
                                            ? "bg-indigo-600 text-white shadow-sm"
                                            : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                                    }`}
                                >
                                    {tab.label}
                                </button>
                            ))}
                        </div>
                        <div className="text-xs text-slate-500 font-bold">
                            סך הכל מוצגים: {suggestions.length} רעיונות
                        </div>
                    </div>

                    {suggestions.length === 0 ? (
                        <div className="bg-white border border-slate-200 rounded-2xl p-12 text-center flex flex-col items-center justify-center space-y-3">
                            <BookOpen className="w-12 h-12 text-slate-300" />
                            <h3 className="font-bold text-slate-700 text-lg">אין הצעות תוכן בסטטוס זה</h3>
                            <p className="text-sm text-slate-400 max-w-md">
                                לחץ על כפתור "הפעל סריקת תוכן כעת" למעלה כדי למצוא רעיונות חדשים מהרשת המותאמים למילות המפתח שלך.
                            </p>
                        </div>
                    ) : (
                        <div className="grid grid-cols-1 gap-6">
                            {suggestions.map((item) => {
                                const currentDraft = editingPosts[item.id] !== undefined ? editingPosts[item.id] : item.draft_post_he;
                                return (
                                    <div key={item.id} className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-4 relative">
                                        <div className="flex items-start justify-between gap-4">
                                            <div>
                                                <div className="flex items-center gap-2 mb-1">
                                                    <span className="bg-indigo-50 text-indigo-700 px-2.5 py-0.5 rounded-full text-xs font-bold">
                                                        מילת מפתח: {item.matched_keyword}
                                                    </span>
                                                    <span className="text-xs text-slate-400">
                                                        {item.created_at ? new Date(item.created_at).toLocaleDateString("he-IL") : ""}
                                                    </span>
                                                </div>
                                                <h3 className="text-lg font-black text-slate-800">{item.title}</h3>
                                            </div>
                                            <div>
                                                {item.status === "PENDING" && (
                                                    <span className="bg-amber-50 text-amber-700 border border-amber-200 px-3 py-1 rounded-full text-xs font-bold">
                                                        ⏳ ממתין לאישור
                                                    </span>
                                                )}
                                                {item.status === "APPROVED" && (
                                                    <span className="bg-emerald-50 text-emerald-700 border border-emerald-200 px-3 py-1 rounded-full text-xs font-bold">
                                                        ✅ מאושר (נשמר ב-RAG)
                                                    </span>
                                                )}
                                                {item.status === "REJECTED" && (
                                                    <span className="bg-rose-50 text-rose-700 border border-rose-200 px-3 py-1 rounded-full text-xs font-bold">
                                                        ❌ נדחה
                                                    </span>
                                                )}
                                            </div>
                                        </div>

                                        <div className="bg-slate-50 p-4 rounded-xl space-y-2 border border-slate-100 text-sm">
                                            <div>
                                                <strong className="text-slate-700 block mb-0.5">סיכום קצר למנהל העסק:</strong>
                                                <p className="text-slate-600 leading-relaxed">{item.summary_he}</p>
                                            </div>
                                            <div>
                                                <strong className="text-slate-700 block mb-0.5">סיבת רלוונטיות למותג:</strong>
                                                <p className="text-slate-500 text-xs">{item.relevance_reason}</p>
                                            </div>
                                            {item.source_url && (
                                                <div className="pt-1">
                                                    <a
                                                        href={item.source_url}
                                                        target="_blank"
                                                        rel="noopener noreferrer"
                                                        className="text-xs text-indigo-600 hover:underline flex items-center gap-1 font-medium"
                                                    >
                                                        <Globe className="w-3 h-3" />
                                                        מקור ברשת: {item.source_url}
                                                    </a>
                                                </div>
                                            )}
                                        </div>

                                        <div className="space-y-2">
                                            <label className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
                                                <Edit3 className="w-3.5 h-3.5 text-indigo-600" />
                                                טיוטת פוסט מוכנה לפרסום באינסטגרם / וואטסאפ (ניתן לערוך חופשי לפני אישור):
                                            </label>
                                            <textarea
                                                value={currentDraft}
                                                onChange={(e) => setEditingPosts({ ...editingPosts, [item.id]: e.target.value })}
                                                rows={4}
                                                disabled={item.status !== "PENDING"}
                                                className="w-full p-3 bg-white rounded-xl border border-slate-200 focus:ring-2 focus:ring-indigo-500 outline-none text-sm leading-relaxed disabled:bg-slate-50 disabled:text-slate-500"
                                            />
                                        </div>

                                        {item.status === "PENDING" && (
                                            <div className="flex items-center justify-end gap-3 pt-2 border-t border-slate-100">
                                                <button
                                                    onClick={() => handleDecision(item.id, "REJECT")}
                                                    className="flex items-center gap-1.5 bg-rose-50 hover:bg-rose-100 text-rose-700 px-4 py-2.5 rounded-xl font-bold text-xs transition active:scale-95"
                                                >
                                                    <XCircle className="w-4 h-4" />
                                                    דחה הצעה
                                                </button>
                                                <button
                                                    onClick={() => handleDecision(item.id, "APPROVE", currentDraft)}
                                                    className="flex items-center gap-1.5 bg-emerald-600 hover:bg-emerald-700 text-white px-6 py-2.5 rounded-xl font-bold text-xs shadow-sm transition active:scale-95"
                                                >
                                                    <CheckCircle className="w-4 h-4" />
                                                    אשר ושמור למאגר ההשראה (RAG) 🚀
                                                </button>
                                            </div>
                                        )}
                                    </div>
                                );
                            })}
                        </div>
                    )}
                </div>
            )}
        </div>
    );
}
