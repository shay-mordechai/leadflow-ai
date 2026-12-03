"use client";

import { useEffect, useState } from "react";

declare global {
  interface Window {
    FB?: {
      init: (options: { appId: string; cookie: boolean; xfbml: boolean; version: string }) => void;
      login: (callback: (response: MetaLoginResponse) => void, options: Record<string, unknown>) => void;
    };
  }
}

type MetaLoginResponse = {
  code?: string;
  authResponse?: { code?: string };
  data?: { waba_id?: string; phone_number_id?: string };
};

export default function WhatsAppSettingsPage() {
  const [sdkReady, setSdkReady] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [status, setStatus] = useState("Not connected");
  const [message, setMessage] = useState("");

  useEffect(() => {
    const appId = process.env.NEXT_PUBLIC_META_APP_ID;
    if (!appId) {
      setMessage("Meta app ID is not configured.");
      return;
    }

    const script = document.createElement("script");
    script.src = "https://connect.facebook.net/en_US/sdk.js";
    script.async = true;
    script.onload = () => {
      window.FB?.init({ appId, cookie: true, xfbml: true, version: "v21.0" });
      setSdkReady(Boolean(window.FB));
    };
    script.onerror = () => setMessage("Could not load the Meta signup SDK.");
    document.body.appendChild(script);
    return () => script.remove();
  }, []);

  const connect = () => {
    if (!window.FB) {
      setStatus("Connection failed");
      setMessage("Meta SDK is unavailable. Reload the page and try again.");
      return;
    }

    setConnecting(true);
    setStatus("Connecting");
    setMessage("");
    window.FB.login(
      async (response) => {
        const code = response.code || response.authResponse?.code;
        const wabaId = response.data?.waba_id;
        const phoneNumberId = response.data?.phone_number_id;
        if (!code || !wabaId || !phoneNumberId) {
          setStatus("Connection failed");
          setMessage("Signup did not return the required WhatsApp account details.");
          setConnecting(false);
          return;
        }

        try {
          const result = await fetch("/api/v1/integrations/meta/embedded-signup", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            credentials: "include",
            body: JSON.stringify({ code, waba_id: wabaId, phone_number_id: phoneNumberId }),
          });
          if (!result.ok) throw new Error("Meta connection request failed");
          const data = await result.json();
          setStatus("Connected");
          setMessage(`Connected: ${data.phone_number}`);
        } catch {
          setStatus("Connection failed");
          setMessage("Could not connect WhatsApp Business.");
        } finally {
          setConnecting(false);
        }
      },
      {
        config_id: process.env.NEXT_PUBLIC_META_EMBEDDED_SIGNUP_CONFIG_ID,
        response_type: "code",
        extras: { setup: { channel: "WHATSAPP" }, sessionInfoVersion: "3" },
      },
    );
  };

  return (
    <main className="mx-auto max-w-3xl p-6" dir="rtl">
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h1 className="text-xl font-black">WhatsApp Business</h1>
        <p className="mt-2 text-sm text-slate-500">
          Connect your Meta WhatsApp Business account and synchronize mobile replies.
        </p>
        <div className="mt-5 flex items-center gap-3">
          <button
            type="button"
            disabled={!sdkReady || connecting}
            onClick={connect}
            className="rounded-xl bg-emerald-600 px-5 py-3 text-sm font-bold text-white disabled:opacity-60"
          >
            {connecting ? "Connecting..." : "Connect WhatsApp Business"}
          </button>
          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold">{status}</span>
        </div>
        {message && <p className="mt-3 text-sm text-slate-600">{message}</p>}
      </section>
    </main>
  );
}