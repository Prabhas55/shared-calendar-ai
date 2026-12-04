import { getServerSession } from "next-auth";
import { authOptions } from "@/lib/auth";
import SignIn from "@/components/SignIn";
import CalendarApp from "@/components/CalendarApp";

export const dynamic = "force-dynamic";

export default async function Home({ searchParams }: { searchParams: { error?: string } }) {
  const session = await getServerSession(authOptions);
  const name = (session?.user as any)?.displayName;
  if (!session || !name) return <SignIn error={searchParams?.error} />;
  return <CalendarApp userName={name} email={session.user?.email || ""} />;
}
