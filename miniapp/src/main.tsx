/* Точка входа: единственный импорт слоя токенов и стилей. */

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./tokens.css";
import "./app.css";
import "./components/components.css";

const container = document.getElementById("root");
if (!container) {
  throw new Error("root container missing");
}

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
