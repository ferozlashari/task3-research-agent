import "./globals.css";
export const metadata = { title: "Research Agent", description: "AI agent that uses web search, a calculator and a file reader" };
export default function RootLayout({ children }) {
  return (<html lang="en"><body>{children}</body></html>);
}
