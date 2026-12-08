import { createRoot } from "react-dom/client";
import App from "./App";
import "./schedule.css";

const root = document.getElementById("root");
createRoot(root).render(<App name={root.dataset.name || ""} />);
