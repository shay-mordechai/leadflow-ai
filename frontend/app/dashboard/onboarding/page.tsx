// frontend/app/dashboard/onboarding/page.tsx
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import OnboardingWizard from "./onboarding-wizard";

async function getOnboardingStatus(token: string) {
    const apiUrl = process.env.INTERNAL_API_URL || "http://127.0.0.1:8000";
    try {
        const res = await fetch(`${apiUrl}/api/v1/onboarding/status`, {
            headers: { Authorization: `Bearer ${token}` },
            cache: "no-store",
        });
        if (!res.ok) return null;
        return await res.json();
    } catch {
        return null;
    }
}

export default async function OnboardingPage() {
    const cookieStore = await cookies();
    const token = cookieStore.get("access_token")?.value;

    if (!token) {
        redirect("/login");
    }

    const statusData = await getOnboardingStatus(token);

    return (
        <div className="min-h-screen bg-slate-50 py-12 px-4 font-sans text-slate-800" dir="rtl">
            <div className="max-w-2xl mx-auto">
                <div className="text-center mb-8">
                    <h1 className="text-3xl font-black text-slate-900 tracking-tight">
                        אשף הקמת עסק ומוח AI 🚀
                    </h1>
                    <p className="text-sm text-slate-500 mt-2">
                        הגדר את פרטי העסק והידע שלך כדי שהסוכן החכם יוכל לטפל בלידים באופן אוטומטי בוואטסאפ.
                    </p>
                </div>
                <OnboardingWizard token={token} initialStatus={statusData} />
            </div>
        </div>
    );
}
