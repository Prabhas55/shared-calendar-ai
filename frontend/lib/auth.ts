import type { NextAuthOptions } from "next-auth";
import GoogleProvider from "next-auth/providers/google";

export function allowedUsers(): Record<string, string> {
  const out: Record<string, string> = {};
  for (const chunk of (process.env.ALLOWED_USERS || "").split(";")) {
    const i = chunk.indexOf("=");
    if (i > 0) out[chunk.slice(0, i).trim().toLowerCase()] = chunk.slice(i + 1).trim();
  }
  return out;
}

export const authOptions: NextAuthOptions = {
  providers: [
    GoogleProvider({
      clientId: process.env.GOOGLE_CLIENT_ID || "",
      clientSecret: process.env.GOOGLE_CLIENT_SECRET || "",
    }),
  ],
  session: { strategy: "jwt" },
  callbacks: {
    async signIn({ user }) {
      return !!user.email && !!allowedUsers()[user.email.toLowerCase()];
    },
    async jwt({ token }) {
      if (token.email) token.displayName = allowedUsers()[String(token.email).toLowerCase()];
      return token;
    },
    async session({ session, token }) {
      (session.user as any).displayName = token.displayName;
      return session;
    },
  },
  pages: { error: "/" },
};
