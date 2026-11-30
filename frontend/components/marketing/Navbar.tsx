// frontend/components/marketing/Navbar.tsx
import Link from 'next/link';

export default function Navbar() {
  return (
    <nav
      dir="rtl"
      className="fixed top-0 inset-x-0 z-50 bg-[#050B14]/80 backdrop-blur-md border-b border-white/[0.08]"
    >
      <div className="max-w-6xl mx-auto px-6 h-16 flex justify-between items-center">
        <Link href="/" className="flex items-center gap-3 group">
          <img
            src="/logo-1024.jpg"
            alt="MyLeads AI Logo"
            className="w-9 h-9 rounded-xl object-cover ring-1 ring-emerald-400/30 transition-transform duration-200 group-hover:scale-105"
          />
          <span className="text-lg font-extrabold tracking-tight text-white">
            MyLeads<span className="text-emerald-400 mr-1">AI</span>
          </span>
        </Link>

        <div className="flex items-center gap-6">
          <Link
            href="/#how-it-works"
            className="hidden md:block text-sm font-medium text-slate-300 hover:text-white transition-colors"
          >
            איך זה עובד
          </Link>
          <Link
            href="/#pricing"
            className="hidden md:block text-sm font-medium text-slate-300 hover:text-white transition-colors"
          >
            מחירים
          </Link>
          <Link
            href="/privacy"
            className="hidden md:block text-sm font-medium text-slate-300 hover:text-white transition-colors"
          >
            פרטיות
          </Link>
          <Link
            href="/login"
            className="text-sm font-semibold text-slate-200 hover:text-white px-4 py-2 rounded-lg border border-white/10 hover:border-white/20 bg-white/[0.03] transition-colors"
          >
            התחברות
          </Link>
          <Link
            href="/register"
            className="hidden sm:inline-flex items-center text-sm font-bold text-slate-950 bg-emerald-400 hover:bg-emerald-300 px-4 py-2 rounded-lg transition-colors"
          >
            התחל חינם
          </Link>
        </div>
      </div>
    </nav>
  );
}
