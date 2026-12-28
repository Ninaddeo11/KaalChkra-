import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Routes,
  Route,
  Link,
  NavLink,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import {
  LayoutDashboard,
  BrainCircuit,
  Network,
  ShieldAlert,
  History,
  Route as Path,
  Files,
  Database,
  Radio,
  FileText,
  ScrollText,
  Settings,
  PanelLeft,
  Bell,
  LogOut,
  Search,
} from "lucide-react";
import { Brand, Mark } from "./Trace";
import { Public } from "./Public";
import { lazy, Suspense } from "react";
const Views = lazy(async () => ({ default: (await import("./Views")).Views }));
import { api, useUI, useStream, type Data, type Profile } from "./api";
import "@fontsource-variable/inter";
import "@fontsource-variable/space-grotesk";
import "@fontsource-variable/noto-sans-devanagari";
import "@fontsource/jetbrains-mono/400.css";
import "./style.css";
const pages = {
  overview: LayoutDashboard,
  intelligence: BrainCircuit,
  graph: Network,
  incidents: ShieldAlert,
  timeline: History,
  predictions: Path,
  evidence: Files,
  events: Database,
  simulator: Radio,
  reports: FileText,
  audit: ScrollText,
  settings: Settings,
};
const qc = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});
function Workspace() {
  const { online, selected, compact } = useUI();
  const loc = useLocation(),
    nav = useNavigate();
  const page = loc.pathname.split("/")[2] || "overview";
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Profile>("me") });
  const q = useQuery({
    queryKey: ["workspace"],
    queryFn: () => api<Data>("workspace"),
    enabled: !!me.data,
    refetchInterval: online ? false : 5000,
  });
  useStream(q.data?.seq);
  if (me.error || q.error)
    return (
      <button onClick={() => location.reload()}>API unavailable · Retry</button>
    );
  const data = q.data,
    user = me.data;
  if (!data || !user)
    return (
      <div className="loading">
        <Mark />
        Loading workspace…
      </div>
    );
  const incident =
    data.incidents.find((v) => v.id === selected)?.id ||
    data.incidents[0]?.id ||
    "";
  return (
    <div className={"workspace " + (compact ? "compact" : "")}>
      <header>
        <button
          aria-label="Toggle navigation"
          onClick={() => useUI.setState({ compact: !compact })}
        >
          <PanelLeft />
        </button>
        <Link to="/app">
          <Brand />
        </Link>
        <small>
          {user.showcase
            ? "PUBLIC SHOWCASE • SYNTHETIC"
            : user.demo
              ? "DEMO • SYNTHETIC"
              : "LIVE"}
        </small>
        <form
          className="search"
          onSubmit={(e) => {
            e.preventDefault();
            nav(
              "/app/events?q=" +
                encodeURIComponent(
                  String(new FormData(e.currentTarget).get("q")),
                ),
            );
          }}
        >
          <Search />
          <input name="q" placeholder="Search events and entities" />
        </form>
        <select
          aria-label="Active incident"
          value={incident}
          onChange={(e) => {
            useUI.setState({ selected: e.target.value });
            if (loc.pathname.startsWith("/app/incidents/"))
              nav("/app/incidents/" + e.target.value);
          }}
        >
          {data.incidents.map((i) => (
            <option key={i.id}>{i.id}</option>
          ))}
        </select>
        <small>API ● {online ? "Stream online" : "Reconnecting"}</small>
        <Link aria-label="Alerts" to="/app/incidents">
          <Bell />
        </Link>
        <Link to="/app/settings">{user.name}</Link>
        <button
          aria-label="Log out"
          onClick={async () => {
            await api("logout", {});
            qc.clear();
            nav("/login");
          }}
        >
          <LogOut />
        </button>
      </header>
      <aside className="sidebar">
        {Object.entries(pages).map(([p, Icon]) => (
          <NavLink
            end={p === "overview"}
            title={p}
            key={p}
            to={"/app" + (p === "overview" ? "" : "/" + p)}
          >
            <Icon />
            <span>{p === "graph" ? "Threat graph" : p}</span>
          </NavLink>
        ))}
      </aside>
      <main>
        <small>THREAT INTELLIGENCE</small>
        <h1>
          {page === "overview"
            ? "Temporal Intelligence Command Centre"
            : page === "graph"
              ? "Temporal threat graph"
              : page}
        </h1>
        <Suspense fallback={<Mark />}>
          <Views
            key={loc.pathname + loc.search}
            page={page}
            data={data}
            user={user}
            incident={incident}
          />
        </Suspense>
      </main>
    </div>
  );
}
if (localStorage.contrast === "true") document.body.classList.add("contrast");
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={qc}>
    <BrowserRouter>
      <Routes>
        {["/", "/login", "/about", "/methodology"].map((path) => (
          <Route key={path} path={path} element={<Public />} />
        ))}
        <Route path="/app/incidents/:incidentId" element={<Workspace />} />
        <Route path="/app/*" element={<Workspace />} />
        <Route
          path="*"
          element={<Link to="/">Page not found · Return home</Link>}
        />
      </Routes>
    </BrowserRouter>
  </QueryClientProvider>,
);
