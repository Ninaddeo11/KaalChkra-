import { Link, useNavigate, useLocation } from "react-router-dom";
import {
  ArrowRight,
  Network,
  History,
  ScanEye,
  ShieldCheck,
} from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Chakra, Brand, Sky } from "./Chakra";
import { api } from "./api";
import ShlokaExperience from "./ShlokaExperience";
const schema = z.object({
  username: z.string().min(1),
  password: z.string().min(8),
});
function Login() {
  const nav = useNavigate(),
    qc = useQueryClient();
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof schema>>();
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => api<{ local_demo: boolean }>("healthz"),
  });
  return (
    <form
      className="panel login"
      onSubmit={handleSubmit(async (values) => {
        try {
          await api("login", schema.parse(values));
          qc.clear();
          nav("/app");
        } catch (e) {
          setError("root", { message: (e as Error).message });
        }
      })}
    >
      <small>
        <ShieldCheck /> SECURE ACCESS
      </small>
      <h1>Analyst sign in</h1>
      <p>Enter the temporal intelligence workspace.</p>
      <label>
        Username
        <input required autoComplete="username" {...register("username")} />
      </label>
      <label>
        Password
        <input
          required
          type="password"
          minLength={8}
          autoComplete="current-password"
          {...register("password")}
        />
      </label>
      {errors.root && <p role="alert">{errors.root.message}</p>}
      <button className="primary" disabled={isSubmitting}>
        Sign in <ArrowRight />
      </button>
      {health.data?.local_demo && <p>Local demo defaults · admin / local-demo</p>}
      {health.isError && (
        <button type="button" onClick={() => health.refetch()}>
          Retry backend
        </button>
      )}
    </form>
  );
}
function Preview() {
  const query = useQuery({
    queryKey: ["preview"],
    queryFn: () => api<string[]>("preview"),
    refetchInterval: 3000,
  });
  return (
    <div className="path">
      {query.data?.length
        ? query.data.map((v) => <span key={v}>{v}</span>)
        : query.error
          ? "Preview unavailable"
          : "Awaiting scenario events…"}
    </div>
  );
}
export function Public() {
  const path = useLocation().pathname,
    login = path === "/login",
    home = path === "/";
  return (
    <div className="public">
      <Sky />
      <header>
        <Link to="/">
          <Brand />
        </Link>
        <nav>
          <Link to="/about">Platform</Link>
          <Link to="/methodology">Methodology</Link>
        </nav>
        <Link className="outline" to={login ? "/" : "/login"}>
          {login ? "Home" : "Analyst sign in"} <ArrowRight />
        </Link>
      </header>
      {login ? (
        <main className="signin">
          <div>
            <div className="water">
              <Chakra />
            </div>
            <ShlokaExperience />
            <a href="#access">Skip intro ↓</a>
          </div>
          <div id="access">
            <Login />
          </div>
        </main>
      ) : (
        <>
          <main className="hero">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="copy"
            >
              <small className="kicker">TEMPORAL THREAT INTELLIGENCE</small>
              <h1>
                {home ? (
                  <>
                    Where time
                    <br />
                    <em>reveals every trace.</em>
                  </>
                ) : path === "/about" ? (
                  "The platform"
                ) : (
                  "Methodology"
                )}
              </h1>
              <p>
                {path === "/methodology"
                  ? "Within ten minutes, score time (30%), identity (30%), device (25%) and anomaly (15%). Two signals must exceed 0.3. Links need 60 points and incidents need 65."
                  : "Connect physical access, identity and network events into a single, evidence-backed attack timeline."}
              </p>
              <div className="row">
                <Link className="primary" to="/login">
                  Enter command centre <ArrowRight />
                </Link>
                <a href="#platform">Explore platform ↓</a>
              </div>
              <div className="inscription" lang="sa">
                समय साक्षी है। सत्य प्रकट होगा।
              </div>
            </motion.div>
            <div className="cosmos">
              <Chakra />
              <div className="flare" />
            </div>
          </main>
          <div className="ribbon">
            <span>कालचक्र</span>
            <i />
            Every action leaves a trace. Every trace reveals a connection. Every
            connection tells a story.
            <i />
          </div>
          <section id="platform">
            <small>INVESTIGATION WORKFLOW</small>
            <h2>From event to evidence</h2>
            <div className="cards">
              {[
                [
                  Network,
                  "Correlate",
                  "Resolve entities and link events across three domains.",
                ],
                [
                  History,
                  "Reconstruct",
                  "Replay observed connections in chronological order.",
                ],
                [
                  ScanEye,
                  "Anticipate",
                  "Inspect possible next steps separately from observations.",
                ],
              ].map(([Icon, title, text]) => (
                <article className="panel" key={String(title)}>
                  <Icon />
                  <h3>{String(title)}</h3>
                  <p>{String(text)}</p>
                </article>
              ))}
            </div>
            <div className="panel">
              <small>LAB-7 • SYNTHETIC PATH PREVIEW</small>
              <Preview />
              <p>
                FastAPI validates events and stores them in PostgreSQL. NetworkX
                builds the graph. WebSockets connect it to the React and
                Cytoscape investigation workspace.
              </p>
            </div>
            <ShlokaExperience />
          </section>
        </>
      )}
    </div>
  );
}
