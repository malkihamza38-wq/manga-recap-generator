import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Manga Recap Generator",
  description: "Génère automatiquement des vidéos manga recap avec IA",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="fr">
      <body style={{ margin: 0, fontFamily: "system-ui, -apple-system, sans-serif", background: "#0a0a0a", color: "#ededed" }}>
        {children}
      </body>
    </html>
  );
}
