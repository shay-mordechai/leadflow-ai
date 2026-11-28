"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { Building2, BookOpen, CheckCircle2, ArrowLeft, Loader2 } from "lucide-react";
import toast from "react-hot-toast";

export default function OnboardingWizard({ token, initialStatus }: { token: string, initialStatus: any }) {
    const router = useRouter();
    const [step, setStep] = useState(1);
    const [loading, setLoading] = useState(false);
    const [bName, setBName] = useState(initialStatus?.business_name || "");
    const [bType, setBType] = useState(initialStatus?.business_type || "");
    const [services, setServices] = useState("");

    const handle1 = async (e: React.FormEvent) => {
        e.preventDefault();
        setLoading(true);
        const res = await fetch("/api/v1/onboarding/profile", {
            method: "POST",
            headers: { "Content-Type": "application/json", "Authorization": `Bearer ${token}` },
            body: JSON.stringify({ business_name: bName, business_type: bType })
        });
        setLoading(false);
        if (res.ok) { toast.success("נשמר!"); setStep(2); } else { toast.error("שגיאה."); }
    };

    const handle2 = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!services.trim()) { toast.error("נא להזין שירותים."); return; }
        setLoading(true);
        const res = await fetch("/api/v1/onboarding/knowledge", {
            method: "POST",
            headers: { "Content-Type": "application/json", "Authorization": `Bearer ${token}` },
            body: JSON.stringify({ services_and_prices: services })
        });
        setLoading(false);
        if (res.ok) { toast.success("עודכן!"); setStep(3); } else { toast.error("שגיאה."); }
    };

    const url = typeof window !== "undefined" ? `${window.location.origin}/api/v1/webhooks/campaign/${token.substring(0, 10)}` : "";

    return (
        <div className="bg-white rounded-2xl shadow-xl border overflow-hidden">
            <div className="bg-slate-100 p-4 border-b flex justify-between text-xs font-bold text-slate-500">
                <span>1. עסק</span><span>2. מחירון</span><span>3. לידים</span>
            </div>
            <div className="p-8">
                {step === 1 && (
                    <form onSubmit={handle1} className="space-y-4">
                        <h2 className="text-xl font-black flex items-center gap-2"><Building2 className="w-6 h-6 text-indigo-600" />שלב 1</h2>
                        <div><label className="block text-xs font-bold mb-1">שם העסק</label>
                        <input type="text" required value={bName} onChange={(e) => setBName(e.target.value)} placeholder="קליניקה" className="w-full px-4 py-3 bg-slate-50 rounded-xl border text-sm" /></div>
                        <div><label className="block text-xs font-bold mb-1">תחום</label>
                        <input type="text" required value={bType} onChange={(e) => setBType(e.target.value)} placeholder="טיפולים" className="w-full px-4 py-3 bg-slate-50 rounded-xl border text-sm" /></div>
                        <div className="flex justify-end pt-4"><button type="submit" disabled={loading} className="bg-indigo-600 text-white px-8 py-3.5 rounded-xl font-bold flex items-center gap-2">{loading ? <Loader2 className="w-5 h-5 animate-spin" /> : <>המשך <ArrowLeft className="w-4 h-4" /></>}</button></div>
                    </form>
                )}
                {step === 2 && (
                    <form onSubmit={handle2} className="space-y-4">
                        <h2 className="text-xl font-black flex items-center gap-2"><BookOpen className="w-6 h-6 text-indigo-600" />שלב 2</h2>
                        <div><label className="block text-xs font-bold mb-1">שירותים ומחירים</label>
                        <textarea required rows={4} value={services} onChange={(e) => setServices(e.target.value)} placeholder="טיפול - 350₪..." className="w-full px-4 py-3 bg-slate-50 rounded-xl border text-sm" /></div>
                        <div className="flex justify-between pt-4"><button type="button" onClick={() => setStep(1)} className="bg-slate-100 px-6 py-3.5 rounded-xl font-bold">חזור</button>
                        <button type="submit" disabled={loading} className="bg-indigo-600 text-white px-8 py-3.5 rounded-xl font-bold flex items-center gap-2">{loading ? <Loader2 className="w-5 h-5 animate-spin" /> : <>סיים <ArrowLeft className="w-4 h-4" /></>}</button></div>
                    </form>
                )}
                {step === 3 && (
                    <div className="space-y-6 text-center py-4">
                        <div className="w-16 h-16 bg-emerald-100 text-emerald-600 rounded-full flex items-center justify-center mx-auto mb-4"><CheckCircle2 className="w-10 h-10" /></div>
                        <h2 className="text-2xl font-black">העסק מוכן!</h2>
                        <div className="bg-slate-50 p-4 rounded-xl border text-right max-w-lg mx-auto space-y-2">
                            <label className="block text-xs font-bold">Webhook:</label>
                            <div className="flex items-center gap-2">
                                <input type="text" readOnly value={url} className="w-full px-3 py-2 bg-white rounded-lg border text-xs font-mono" />
                                <button onClick={() => { navigator.clipboard.writeText(url); toast.success("הועתק!"); }} className="bg-indigo-600 text-white px-4 py-2 rounded-lg font-bold text-xs">העתק</button>
                            </div>
                        </div>
                        <div className="pt-6"><button onClick={() => router.push("/dashboard")} className="w-full max-w-md bg-slate-900 text-white py-4 rounded-xl font-bold shadow-lg">מעבר לדשבורד 🚀</button></div>
                    </div>
                )}
            </div>
        </div>
    );
}
