import "./globals.css";

export const metadata = { title: "Shared Calendar", description: "Shared Google Calendar with live conflict detection" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
