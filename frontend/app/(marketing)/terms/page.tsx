// frontend/app/(marketing)/terms/page.tsx
import { Metadata } from "next";

// Server-side SEO metadata for the terms of service page
export const metadata: Metadata = {
  title: "תנאי שימוש | MyLeads AI",
  description:
    "תנאי השימוש של MyLeads AI — חלוקת אחריות, עמידה בחוק התקשורת, קניין רוחני, שיפוי והגבלת אחריות.",
};

export default function TermsPage() {
  return (
    <div
      className="max-w-4xl mx-auto px-6 py-16 text-slate-200 leading-relaxed"
      dir="rtl"
    >
      <h1 className="text-3xl md:text-4xl font-bold mb-3 text-white">
        תנאי שימוש
      </h1>
      <p className="text-sm text-slate-400 mb-10 border-b border-white/10 pb-4">
        עודכן לאחרונה: דצמבר 2026
      </p>

      <div className="space-y-8 text-slate-300">
        {/* Section 1: Acceptance and service definition */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            1. הסכמה לתנאים והגדרת השירות
          </h2>
          <p>
            ברוכים הבאים לפלטפורמת{" "}
            <strong className="text-white">MyLeads AI</strong> (המופעלת בכתובת{" "}
            <span dir="ltr">my-leads.app</span> על ידי שי מרדכי, להלן:{" "}
            <strong className="text-white">&quot;מפעיל המערכת&quot;</strong>).
            המערכת מספקת לעסקים שירות תוכנה (SaaS) לקליטת לידים וניהול מענה
            עסקי אוטומטי באמצעות וואטסאפ. הרישום למערכת או השימוש בה מהווים
            הסכמה מלאה לתנאי שימוש אלו ולמדיניות הפרטיות. הלקוח מצהיר כי הוא
            בגיר (מעל גיל 18) ובעל סמכות להתקשר בהסכם זה בשם העסק שהוא מייצג.
          </p>
        </section>

        {/* Section 2: Controller vs. processor data separation */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            2. חלוקת אחריות על המידע (בעל שליטה מול מחזיק)
          </h2>
          <p>
            ביחס לנתוני הלידים ולקוחות הקצה הנקלטים או מנוהלים במערכת, בעל העסק
            (הלקוח) הוא{" "}
            <strong className="text-white">&quot;בעל השליטה במאגר&quot;</strong>{" "}
            כהגדרתו בחוק הגנת הפרטיות, התשמ&quot;א-1981, ונושא במלוא האחריות
            לחוקיות איסוף המידע. מפעיל המערכת משמש כספק טכני{" "}
            <strong className="text-white">(&quot;מחזיק&quot;)</strong> המעבד את
            המידע מטעם בעל העסק, לצורך אספקת השירות ועל פי הגדרותיו בלבד.
          </p>
        </section>

        {/* Section 3: Anti-spam compliance and acceptable use policy */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            3. עמידה בחוק התקשורת (חוק הספאם) ושימוש מותר
          </h2>
          <p className="mb-3">
            הלקוח מתחייב לעשות שימוש במערכת באופן חוקי בלבד, ובפרט:
          </p>
          <ul className="list-disc pr-6 space-y-2">
            <li>
              לפנות דרך המערכת אך ורק ללידים שהשאירו פרטים מרצונם ונתנו הסכמה
              מפורשת לקבלת פנייה, בהתאם לסעיף 30א לחוק התקשורת (בזק ושידורים),
              התשמ&quot;ב-1982.
            </li>
            <li>
              לעמוד בכללי השימוש של Meta ו-WhatsApp Business ולהימנע ממשלוח
              הודעות המוניות בלתי רצויות (ספאם), הטרדה, התחזות, לשון הרע או
              תוכן בלתי חוקי.
            </li>
            <li>
              להימנע מכל ניסיון לפגוע באבטחת המערכת, לעקוף מכסות שימוש או בקרות
              גישה, לבצע הנדסה הופכית (Reverse Engineering), סריקה אוטומטית או
              החדרת קוד זדוני.
            </li>
            <li>
              לשמור בסודיות על פרטי ההתחברות, מפתחות ה-API וה-Webhook של
              חשבונו, ולפקח על כל מורשה גישה מטעמו.
            </li>
          </ul>
        </section>

        {/* Section 4: AI-generated content disclaimer */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            4. מגבלות בינה מלאכותית (AI) ואחריות לתוכן
          </h2>
          <p>
            הודעות המערכת מנוסחות אוטומטית באמצעות מודלי בינה מלאכותית על בסיס
            מאגר הידע וההנחיות שבעל העסק הזין. אף שהמערכת כוללת בקרות אבטחה
            וסינון לצמצום שגיאות, ייתכנו אי-דיוקים בתשובות אוטומטיות. הלקוח
            אחראי באופן בלעדי לבדוק את הגדרות הידע, לפקח על פעילות הסוכן ולאמת
            הצעות מחיר, תנאי שירות, זמינות והתחייבויות עסקיות מול לקוחותיו.
          </p>
        </section>

        {/* Section 5: Intellectual property rights */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            5. קניין רוחני
          </h2>
          <p className="mb-3">
            כלל זכויות הקניין הרוחני בפלטפורמה, בקוד המקור, בארכיטקטורה, בעיצוב
            ובמותג <strong className="text-white">MyLeads AI</strong> הן רכושו
            הבלעדי של מפעיל המערכת. ללקוח מוענקת זכות שימוש מוגבלת ואינה
            בלעדית בשירות לתקופת המנוי בלבד.
          </p>
          <p>
            מלוא הזכויות בתכנים, במסמכי מאגר הידע ובנתוני הלידים שמעלה הלקוח
            נותרות בבעלות הלקוח. הלקוח מעניק למפעיל המערכת רישיון מוגבל, לא
            בלעדי וללא תמלוגים לעבד, לאחסן ולגבות תכנים אלו אך ורק ככל הנדרש
            לצורך הפעלת השירות ואבטחתו.
          </p>
        </section>

        {/* Section 6: Subscriptions, quotas, cancellation, and suspension */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            6. מנויים, מכסות שימוש, ביטול והשעיה
          </h2>
          <ul className="list-disc pr-6 space-y-2">
            <li>
              <strong className="text-white">מסלולים ומכסות:</strong> השימוש
              בשירות כפוף למכסות המסלול שנבחר (לרבות נפח לידים, הודעות וצריכת
              טוקנים של AI). בחריגה ממכסות המסלול רשאי מפעיל המערכת להאט או
              להשהות מענה אוטומטי עד לשדרוג המסלול או תחילת מחזור החיוב הבא.
            </li>
            <li>
              <strong className="text-white">חידוש וביטול בידי הלקוח:</strong>{" "}
              מנוי מתחדש אוטומטית בהתאם למחזור החיוב שנבחר. ניתן לבטל את המנוי
              בכל עת לפני מועד החיוב הבא דרך ממשק החשבון או בפנייה בדוא&quot;ל,
              והשירות יסתיים בתום התקופה שכבר שולמה.
            </li>
            <li>
              <strong className="text-white">השעיה או הפסקה בידי המפעיל:</strong>{" "}
              מפעיל המערכת רשאי להשעות או להפסיק מיידית גישה לחשבון במקרה של
              אי-תשלום, הפרה מהותית של תנאים אלו, חשד סביר לשליחת ספאם או שימוש
              לרעה, או אירוע אבטחה/תקיפת סייבר המסכנים את התשתית או לקוחות
              אחרים.
            </li>
            <li>
              <strong className="text-white">מחיקת נתונים בסיום התקשרות:</strong>{" "}
              על הלקוח לייצא את נתוניו לפני סיום המנוי. לאחר סיום ההתקשרות או
              ביטול החשבון יימחקו הנתונים תוך עד 30 ימים (בכפוף לחובות שמירה
              על פי דין).
            </li>
          </ul>
        </section>

        {/* Section 7: Customer indemnification */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            7. אחריות ושיפוי מצד הלקוח
          </h2>
          <p>
            הלקוח יישא במלוא האחריות לכל נזק, תביעה או דרישה של צד שלישי (לרבות
            לידים, לקוחות קצה או רשויות) הנובעים משימושו במערכת, מתכנים שהזין
            או משליחת הודעות בניגוד לדין ולסעיף 30א לחוק התקשורת. הלקוח מתחייב
            לשפות את מפעיל המערכת בגין כל נזק ישיר, קנס, פיצוי והוצאות משפטיות
            סבירות שייגרמו לו עקב הפרת תנאי הסכם זה או פעילות בלתי חוקית מטעם
            הלקוח.
          </p>
        </section>

        {/* Section 8: Service availability and limitation of liability */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            8. זמינות השירות והגבלת אחריות
          </h2>
          <p className="mb-3">
            השירות ניתן כפי שהוא (<span dir="ltr">AS-IS</span>) ועל בסיס זמינות
            (<span dir="ltr">AS-AVAILABLE</span>). אף שאנו פועלים לשמירה על
            זמינות ואבטחה גבוהות, המערכת תלויה בין היתר בספקי תקשורת וענן
            חיצוניים (כגון Meta, Google ותשתיות אינטרנט), ולא ניתן להבטיח פעילות
            רציפה או חסינות מוחלטת מפני תקלות או השבתות.
          </p>
          <p>
            במידה המרבית המותרת על פי דין, מפעיל המערכת לא יישא באחריות לנזקים
            עקיפים, תוצאתיים או אובדן הכנסות/רווחים הנובעים מהשימוש בשירות או
            מאי-יכולת להשתמש בו. בכל מקרה שבו תיקבע אחריות כלשהי על מפעיל
            המערכת מכל עילה שהיא, תוגבל חבותו המצטברת לסכום ששולם בפועל על ידי
            הלקוח עבור השירות במהלך{" "}
            <strong className="text-white">שלושת (3) החודשים</strong> שקדמו
            למועד האירוע נושא התביעה.
          </p>
        </section>

        {/* Section 9: Amendments, governing law, and jurisdiction */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            9. שינויים בתנאים, דין חל וסמכות שיפוט
          </h2>
          <p className="mb-3">
            מפעיל המערכת רשאי לעדכן תנאי שימוש אלו מעת לעת. על שינויים מהותיים
            תימסר הודעה באתר או בדוא&quot;ל ללקוחות רשומים לפחות 30 ימים מראש.
            המשך שימוש במערכת לאחר כניסת השינויים לתוקף מהווה הסכמה לנוסח
            המעודכן.
          </p>
          <p>
            על הסכם זה ועל השימוש במערכת יחולו אך ורק דיני מדינת ישראל. סמכות
            השיפוט הייחודית והבלעדית בכל מחלוקת הנובעת מהסכם זה תהא נתונה לבתי
            המשפט המוסמכים במחוז תל-אביב או במחוז חיפה.
          </p>
        </section>

        {/* Section 10: Contact details */}
        <section>
          <h2 className="text-xl font-semibold mb-3 text-emerald-400">
            10. יצירת קשר
          </h2>
          <p>
            לכל שאלה, בירור חשבון או פנייה בנוגע לתנאי השימוש ניתן ליצור קשר
            בדוא&quot;ל:{" "}
            <a
              href="mailto:shay.mordechai@proton.me"
              className="text-emerald-400 hover:text-emerald-300 underline"
              dir="ltr"
            >
              shay.mordechai@proton.me
            </a>
            .
          </p>
        </section>
      </div>
    </div>
  );
}
