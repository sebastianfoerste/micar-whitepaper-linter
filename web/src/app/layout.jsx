import "./globals.css";

export const metadata = {
  title: "MiCAR white paper checker",
  description:
    "First-pass screening of a draft crypto-asset white paper against MiCAR Annexes I, II and III. Not legal advice.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>
        {children}
        <noscript>JavaScript is required to run the checks.</noscript>
      </body>
    </html>
  );
}
