"use client";
import { signIn } from "next-auth/react";

export default function SignIn({ error }: { error?: string }) {
  return (
    <main className="center">
      <div className="card">
        <h1>Shared Calendar</h1>
        <p className="muted">Sign in with your Google account to view and manage the team calendar.</p>
        {error && <div className="banner error">Sign-in failed or this account is not allowed.</div>}
        <button className="btn primary" onClick={() => signIn("google", { callbackUrl: "/" })}>
          Sign in with Google
        </button>
      </div>
    </main>
  );
}
