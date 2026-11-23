import "./globals.css";

export const metadata = {
  title: "LexSentinel EU",
  description: "Articulado vigente del BOE y EUR-Lex, con parada humana.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="es">
      <body>
        <header className="mast">
          <p className="kicker">Boletín de trabajo · no es un dictamen</p>
          <div className="mast-row">
            <strong>LexSentinel EU</strong>
            <nav>
              <a href="/">Consulta</a>
              <a href="/queue">Cola</a>
            </nav>
          </div>
        </header>
        {children}
      </body>
    </html>
  );
}
