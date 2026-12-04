// frontend/app/dashboard/integrations/integrations-client.tsx
"use client";

import toast from 'react-hot-toast';
import { useState } from "react";
import Link from "next/link";
import { LayoutTemplate, Megaphone, Camera, Zap, Settings, X, Copy, CheckCircle2, RefreshCw } from "lucide-react";

interface Integration {
    id: string;
    name: string;
    provider: string;
    icon: any;
    color: string;
    bg: string;
    description: string;
    instructions: string;
}

export default function IntegrationsClient({
    webhookUrl,
    webhookApiKey: initialApiKey,
    metaPageId: initialMetaPageId,
    instagramAccountId: initialIgId,
    isCampaigner
}: {
    webhookUrl: string;
    webhookApiKey: string;
    metaPageId: string;
    instagramAccountId: string;
    isCampaigner: boolean;
}) {
    const [selectedInt, setSelectedInt] = useState<Integration | null>(null);
    const [copied, setCopied] = useState(false);
    const [keyCopied, setKeyCopied] = useState(false);
    const [showAdvanced, setShowAdvanced] = useState(false);
    const [apiKey, setApiKey] = useState(initialApiKey);
    const [metaPageId, setMetaPageId] = useState(initialMetaPageId);
    const [instagramAccountId, setInstagramAccountId] = useState(initialIgId);
    const [rotating, setRotating] = useState(false);
    const [savingMeta, setSavingMeta] = useState(false);
    const [pixelId, setPixelId] = useState("");
    const [accessToken, setAccessToken] = useState("");
    const [capiConfigured, setCapiConfigured] = useState(false);
    const [savingCapi, setSavingCapi] = useState(false);
    const [disconnectingCapi, setDisconnectingCapi] = useState(false);

    const integrations: Integration[] = [
        {
            id: "facebook",
            name: "Facebook Lead Ads",
            provider: "Meta",
            icon: Megaphone,
            color: "text-blue-600",
            bg: "bg-blue-50",
            description: "קבלת לידים מקמפיינים ממומנים בפייסבוק ישירות לבוט.",
            instructions: "הזן את מזהה דף הפייסבוק שלך (Page ID) מטה, והעבר את כתובת הקליטה למנהל הקמפיינים שלך."
        },
        {
            id: "instagram",
            name: "Instagram Ads",
            provider: "Meta",
            icon: Camera,
            color: "text-pink-600",
            bg: "bg-pink-50",
            description: "חיבור טפסי לידים של אינסטגרם למערכת האוטומציה.",
            instructions: "אינסטגרם מנוהלת תחת פייסבוק. הזן את מזהה חשבון האינסטגרם מטה."
        },
        {
            id: "elementor",
            name: "Elementor Forms",
            provider: "WordPress",
            icon: LayoutTemplate,
            color: "text-rose-600",
            bg: "bg-rose-50",
            description: "חיבור טפסי יצירת קשר מאתר הוורדפרס שלך.",
            instructions: "כנס לעריכת הטופס באלמנטור -> בחר 'פעולות אחרי שליחה' -> בחר 'Webhook' -> הדבק שם את הכתובת הבאה:"
        },
        {
            id: "zapier",
            name: "Zapier",
            provider: "Automation",
            icon: Zap,
            color: "text-orange-500",
            bg: "bg-orange-50",
            description: "חיבור ללמעלה מ-5000+ אפליקציות באמצעות זאפייר.",
            instructions: "בזאפייר, צור פעולת Action מסוג 'Webhooks by Zapier' -> בחר 'POST' -> והדבק את הכתובת הבאה בשדה ה-URL:"
        },
        {
            id: "make",
            name: "Make (Integromat)",
            provider: "Automation",
            icon: Settings,
            color: "text-purple-600",
            bg: "bg-purple-50",
            description: "העברת נתונים חכמה באמצעות מערכת Make בחינם.",
            instructions: "ב-Make, הוסף מודול של 'HTTP' -> בחר ב-'Make a request' -> בחר מתודה POST -> והדבק את הכתובת מטה ב-URL:"
        }
    ];

    const handleCopy = () => {
        navigator.clipboard.writeText(webhookUrl);
        setCopied(true);
        toast.success('כתובת הקליטה הועתקה בהצלחה!');
        setTimeout(() => setCopied(false), 2000);
    };

    const handleCopyApiKey = () => {
        navigator.clipboard.writeText(apiKey);
        setKeyCopied(true);
        toast.success('מפתח ה-API הועתק בהצלחה!');
        setTimeout(() => setKeyCopied(false), 2000);
    };

    const handleRotateKey = async () => {
        if (!confirm("האם אתה בטוח שברצונך ליצור מפתח חדש? המפתח הישן יפסיק לעבוד מייד.")) return;
        setRotating(true);
        try {
            const res = await fetch("/api/v1/settings/webhook-key/rotate", {
                method: "POST",
                headers: { "Content-Type": "application/json" }
            });
            const data = await res.json();
            if (res.ok && data.webhook_api_key) {
                setApiKey(data.webhook_api_key);
                toast.success("נוצר מפתח אינטגרציה חדש בהצלחה!");
            } else {
                toast.error("שגיאה ביצירת מפתח חדש");
            }
        } catch {
            toast.error("שגיאת תקשורת עם השרת");
        } finally {
            setRotating(false);
        }
    };

    const handleSaveMeta = async () => {
        setSavingMeta(true);
        try {
            const res = await fetch("/api/v1/settings", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    business_name: "העסק שלי",
                    business_type: "General",
                    meta_page_id: metaPageId,
                    instagram_account_id: instagramAccountId
                })
            });
            if (res.ok) {
                toast.success("הגדרות Meta עודכנו בהצלחה!");
            } else {
                toast.error("שגיאה בשמירת הגדרות Meta");
            }
        } catch {
            toast.error("שגיאת תקשורת");
        } finally {
            setSavingMeta(false);
        }
    };

    const handleSaveCapi = async (event: React.FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setSavingCapi(true);
        try {
            const res = await fetch("/api/v1/settings/meta-capi", {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ pixel_id: pixelId.trim(), access_token: accessToken }),
            });
            if (res.ok) {
                setAccessToken("");
                setCapiConfigured(true);
                toast.success("הגדרות Meta CAPI נשמרו בהצלחה!");
            } else {
                toast.error("שגיאה בשמירת הגדרות Meta CAPI");
            }
        } catch {
            toast.error("שגיאת תקשורת בשמירת הגדרות Meta CAPI");
        } finally {
            setSavingCapi(false);
        }
    };

    const handleDisconnectCapi = async () => {
        setDisconnectingCapi(true);
        try {
            const res = await fetch("/api/v1/settings/meta-capi", { method: "DELETE" });
            if (res.ok) {
                setPixelId("");
                setAccessToken("");
                setCapiConfigured(false);
                toast.success("חיבור Meta CAPI נותק");
            } else {
                toast.error("שגיאה בניתוק Meta CAPI");
            }
        } catch {
            toast.error("שגיאת תקשורת בניתוק Meta CAPI");
        } finally {
            setDisconnectingCapi(false);
        }
    };

    return (
        <div className="space-y-8" dir="rtl">
            <div className="mb-8">
                <h1 className="text-3xl font-black text-slate-800 mb-2">
                    {isCampaigner ? "מרכז אינטגרציות למשווקים" : "חיבור מקורות לידים ודפי נחיתה"}
                </h1>
                <p className="text-slate-600 text-lg">
                    {isCampaigner
                        ? "ניהול חיבורי קמפיינים, Webhooks וכלים מקצועיים עבור הלקוחות שלך."
                        : "הגדר את מקורות הלידים (דפי נחיתה, פייסבוק ואינסטגרם) כדי שהבוט יגיב באופן מיידי."}
                </p>
            </div>

            <section className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                        <h2 className="text-xl font-bold text-slate-800">Meta CAPI ו־Pixel</h2>
                        <p className="text-sm text-slate-600 mt-1">
                            שליחת אירועי המרה ל־Meta כדי למדוד ולשפר את ביצועי הקמפיינים.
                        </p>
                    </div>
                    {capiConfigured && (
                        <span className="rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 px-3 py-1 text-xs font-bold">
                            מחובר (CAPI פעיל)
                        </span>
                    )}
                </div>
                <form onSubmit={handleSaveCapi} className="space-y-4">
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div className="space-y-1">
                            <label htmlFor="meta-pixel-id" className="block text-xs font-bold text-slate-500">
                                מזהה Pixel
                            </label>
                            <input
                                id="meta-pixel-id"
                                type="text"
                                value={pixelId}
                                onChange={(event) => setPixelId(event.target.value)}
                                inputMode="numeric"
                                autoComplete="off"
                                required
                                dir="ltr"
                                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-4 py-3 text-slate-800 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
                            />
                        </div>
                        <div className="space-y-1">
                            <label htmlFor="meta-capi-access-token" className="block text-xs font-bold text-slate-500">
                                Access Token (נשמר בשרת ולא יוצג שוב)
                            </label>
                            <input
                                id="meta-capi-access-token"
                                type="password"
                                value={accessToken}
                                onChange={(event) => setAccessToken(event.target.value)}
                                autoComplete="new-password"
                                required
                                dir="ltr"
                                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-4 py-3 text-slate-800 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
                            />
                        </div>
                    </div>
                    <div className="flex flex-wrap gap-3">
                        <button
                            type="submit"
                            disabled={savingCapi || !pixelId.trim() || !accessToken}
                            className="bg-blue-600 hover:bg-blue-700 text-white font-bold px-6 py-3 rounded-xl shadow-md transition-all disabled:opacity-50"
                        >
                            {savingCapi ? "שומר..." : "שמירת הגדרות CAPI"}
                        </button>
                        {capiConfigured && (
                            <button
                                type="button"
                                onClick={handleDisconnectCapi}
                                disabled={disconnectingCapi}
                                className="bg-white border border-red-200 text-red-700 hover:bg-red-50 font-bold px-6 py-3 rounded-xl transition-colors disabled:opacity-50"
                            >
                                {disconnectingCapi ? "מנתק..." : "ניתוק Meta CAPI"}
                            </button>
                        )}
                    </div>
                </form>
            </section>

            <section className="bg-emerald-50 border border-emerald-100 p-6 rounded-2xl flex flex-wrap items-center justify-between gap-4">
                <div>
                    <h2 className="font-bold text-slate-800">חיבור WhatsApp Business בקליק — Coexistence</h2>
                    <p className="text-sm text-slate-600 mt-1">
                        חבר את החשבון העסקי דרך Meta Embedded Signup והשאר את האפליקציה בשימוש.
                    </p>
                </div>
                <Link
                    href="/dashboard/settings/whatsapp"
                    className="inline-flex items-center justify-center px-5 py-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-bold transition-colors"
                >
                    חיבור WhatsApp
                </Link>
            </section>

            {/* Lead Sources & Webhook Section */}
            <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm mb-8 space-y-6">
                <div>
                    <h2 className="text-xl font-bold text-slate-800 mb-2">חיבור דפי נחיתה וטפסים חיצוניים (Webhook)</h2>
                    <p className="text-slate-600 text-sm mb-4">הדבק את כתובת הקליטה ומפתח ה-API במערכת בניית האתרים שלך (אלמנטור, Zapier, Make):</p>
                    
                    <div className="space-y-3">
                        <label className="block text-xs font-bold text-slate-500">כתובת קליטה (Webhook URL)</label>
                        <div className="flex items-center gap-2">
                            <div className="flex-grow bg-slate-50 border border-slate-200 rounded-xl px-4 py-3 overflow-hidden">
                                <code className="text-blue-600 font-mono text-sm whitespace-nowrap overflow-hidden text-ellipsis block w-full" dir="ltr">
                                    {webhookUrl}
                                </code>
                            </div>
                            <button 
                                onClick={handleCopy}
                                className={`flex items-center gap-2 px-4 py-3 rounded-xl font-bold transition-colors ${copied ? 'bg-emerald-500 text-white' : 'bg-blue-600 hover:bg-blue-700 text-white shadow-md active:scale-95'}`}
                            >
                                {copied ? <CheckCircle2 className="w-5 h-5" /> : <Copy className="w-5 h-5" />}
                                {copied ? 'הועתק!' : 'העתק'}
                            </button>
                        </div>
                    </div>

                    <div className="mt-4 space-y-3">
                        <div className="flex items-center justify-between">
                            <label className="block text-xs font-bold text-slate-500">מפתח אינטגרציה אישי (X-Webhook-Key)</label>
                            <button 
                                onClick={handleRotateKey}
                                disabled={rotating}
                                className="flex items-center gap-1.5 text-xs font-bold text-indigo-600 hover:text-indigo-800 bg-indigo-50 px-3 py-1.5 rounded-lg transition-colors"
                            >
                                <RefreshCw className={`w-3.5 h-3.5 ${rotating ? "animate-spin" : ""}`} />
                                צור מפתח חדש (Rotate)
                            </button>
                        </div>
                        <div className="flex items-center gap-2">
                            <div className="flex-grow bg-slate-50 border border-slate-200 rounded-xl px-4 py-3 overflow-hidden">
                                <code className="text-slate-700 font-mono text-sm whitespace-nowrap overflow-hidden text-ellipsis block w-full" dir="ltr">
                                    {apiKey || "טרם נוצר מפתח"}
                                </code>
                            </div>
                            <button 
                                onClick={handleCopyApiKey}
                                className={`flex items-center gap-2 px-4 py-3 rounded-xl font-bold transition-colors ${keyCopied ? 'bg-emerald-500 text-white' : 'bg-slate-700 hover:bg-slate-800 text-white shadow-md active:scale-95'}`}
                            >
                                {keyCopied ? <CheckCircle2 className="w-5 h-5" /> : <Copy className="w-5 h-5" />}
                                {keyCopied ? 'הועתק!' : 'העתק מפתח'}
                            </button>
                        </div>
                    </div>
                </div>

                <div className="border-t border-slate-100 pt-6">
                    <h3 className="text-lg font-bold text-slate-800 mb-2">חיבור קמפיינים של פייסבוק ואינסטגרם (Lead Ads)</h3>
                    <p className="text-slate-600 text-sm mb-4">הזן את מזהה דף הפייסבוק שלך כדי שנוכל לקלוט לידים ישירות מהמודעות הממומנות:</p>
                    
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                        <div>
                            <label className="block text-xs font-bold text-slate-500 mb-1">מזהה דף פייסבוק (Meta Page ID)</label>
                            <input 
                                type="text"
                                value={metaPageId}
                                onChange={(e) => setMetaPageId(e.target.value)}
                                placeholder="לדוגמה: 1048293849182"
                                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-4 py-3 text-slate-800 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
                                dir="ltr"
                            />
                        </div>
                        <div>
                            <label className="block text-xs font-bold text-slate-500 mb-1">מזהה חשבון אינסטגרם (Instagram Account ID)</label>
                            <input 
                                type="text"
                                value={instagramAccountId}
                                onChange={(e) => setInstagramAccountId(e.target.value)}
                                placeholder="לדוגמה: 17841400000000"
                                className="w-full bg-slate-50 border border-slate-200 rounded-xl px-4 py-3 text-slate-800 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-blue-500"
                                dir="ltr"
                            />
                        </div>
                    </div>

                    <button 
                        onClick={handleSaveMeta}
                        disabled={savingMeta}
                        className="bg-blue-600 hover:bg-blue-700 text-white font-bold px-6 py-3 rounded-xl shadow-md transition-all active:scale-95 disabled:opacity-50"
                    >
                        {savingMeta ? "שומר..." : "שמור הגדרות Meta"}
                    </button>
                </div>
            </div>

            {/* Grid of integration cards */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                {integrations.map((int) => {
                    const Icon = int.icon;
                    return (
                    <div 
                        key={int.id}
                        onClick={() => setSelectedInt(int)}
                        className="bg-white p-6 rounded-2xl border border-slate-200 hover:border-blue-400 hover:shadow-lg transition-all cursor-pointer group flex flex-col h-full"
                    >
                        <div className="flex items-start justify-between mb-4">
                            <div className={`w-14 h-14 rounded-2xl ${int.bg} flex items-center justify-center group-hover:scale-110 transition-transform`}>
                                <Icon className={`w-7 h-7 ${int.color}`} />
                            </div>
                            <span className="text-xs font-bold text-slate-400 bg-slate-50 px-2 py-1 rounded-md">{int.provider}</span>
                        </div>
                        <h3 className="font-black text-xl text-slate-800 mb-2">{int.name}</h3>
                        <p className="text-slate-500 text-sm flex-grow">{int.description}</p>
                        
                        <div className="mt-6 border-t border-slate-100 pt-4 flex items-center justify-between">
                            <span className="text-blue-600 font-bold text-sm">התחבר עכשיו</span>
                            <span className="text-slate-300 font-bold group-hover:text-blue-600 transition-colors">&larr;</span>
                        </div>
                    </div>
                );
            })}
            </div>

            {/* Modal */}
            {selectedInt && (
                <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-sm animate-in fade-in duration-200">
                    <div className="bg-white w-full max-w-xl rounded-3xl shadow-2xl overflow-hidden border border-slate-200 animate-in zoom-in-95 duration-200" dir="rtl">
                        <div className="bg-slate-50 px-6 py-4 border-b border-slate-100 flex items-center justify-between">
                            <div className="flex items-center gap-3">
                                <div className={`w-10 h-10 rounded-xl ${selectedInt.bg} flex items-center justify-center`}>
                                    <selectedInt.icon className={`w-5 h-5 ${selectedInt.color}`} />
                                </div>
                                <h3 className="font-black text-lg text-slate-800">חיבור {selectedInt.name}</h3>
                            </div>
                            <button 
                                onClick={() => setSelectedInt(null)}
                                className="text-slate-400 hover:text-slate-700 bg-slate-100 hover:bg-slate-200 p-2 rounded-full transition-colors"
                            >
                                <X className="w-5 h-5" />
                            </button>
                        </div>
                        <div className="p-6 space-y-6">
                            <div>
                                <h4 className="font-bold text-slate-800 mb-2">איך מבצעים את החיבור?</h4>
                                <p className="text-slate-600 text-sm leading-relaxed">{selectedInt.instructions}</p>
                            </div>
                            <div className="bg-slate-50 p-4 rounded-xl border border-slate-200">
                                <label className="block text-xs font-bold text-slate-500 mb-1">כתובת Webhook אישית</label>
                                <div className="flex items-center gap-2">
                                    <input 
                                        type="text" 
                                        readOnly 
                                        value={webhookUrl} 
                                        className="w-full bg-white border border-slate-200 rounded-lg px-3 py-2 text-xs font-mono text-blue-600"
                                        dir="ltr"
                                    />
                                    <button 
                                        onClick={handleCopy}
                                        className="bg-blue-600 text-white px-3 py-2 rounded-lg text-xs font-bold hover:bg-blue-700 shrink-0"
                                    >
                                        העתק
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}
