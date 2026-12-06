import "./styles/fonts.css";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/dashboard.css";
import "./styles/shell.css";
import "./styles/story.css";
import "./styles/detail.css";
import "./styles/detail-charts.css";
import "./styles/views.css";
import { data } from "./data/bundle";
import { mountApp } from "./components/app";

declare global {
  interface Window {
    __crn?: ReturnType<typeof mountApp>;
  }
}

const app = document.getElementById("app");
if (!app) throw new Error("Dashboard root is missing.");
window.__crn = mountApp(app, data);
