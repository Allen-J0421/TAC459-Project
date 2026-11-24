import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "@fontsource-variable/inter";
import "./styles.css";
import { applyTheme, getPref, resolveTheme } from "./lib/theme";

// Set the theme before the first paint so there's no light/dark flash (App keeps it updated).
applyTheme(resolveTheme(getPref()));

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>,
);
