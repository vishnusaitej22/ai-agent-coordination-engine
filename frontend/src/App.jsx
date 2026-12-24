
import { useEffect, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

async function apiRequest(path, options = {}) {
  const token = sessionStorage.getItem("access_token");

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(data.detail?.message || data.detail || "API request failed");
  }

  return data;
}

function App() {
  const [authMode, setAuthMode] = useState("login");
  const [authUser, setAuthUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState("");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const [page, setPage] = useState("dashboard");
  const [health, setHealth] = useState("checking");
  const [workflows, setWorkflows] = useState([]);
  const [agents, setAgents] = useState([]);
  const [selectedWorkflow, setSelectedWorkflow] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [task, setTask] = useState("");
  const [maxRetries, setMaxRetries] = useState(2);
  const [decisionOptions, setDecisionOptions] = useState("");

  async function loadDashboard() {
    try {
      const [healthData, workflowData, agentData] = await Promise.all([
        apiRequest("/health"),
        apiRequest("/api/v1/workflows?limit=50"),
        apiRequest("/api/v1/agents"),
      ]);

      setHealth(healthData.status || "healthy");
      setWorkflows(workflowData.items || []);
      setAgents(agentData || []);
      setError("");
    } catch (err) {
      setHealth("offline");
      setError(err.message);
    }
  }

  useEffect(() => {
    let cancelled = false;

    async function restoreSession() {
      const token = sessionStorage.getItem("access_token");

      if (!token) {
        setAuthChecking(false);
        return;
      }

      try {
        const profile = await apiRequest("/api/v1/auth/me");

        if (cancelled) return;

        setAuthUser(profile);
        await loadDashboard();
      } catch (err) {
        sessionStorage.removeItem("access_token");
        setAuthUser(null);
      } finally {
        if (!cancelled) {
          setAuthChecking(false);
        }
      }
    }

    restoreSession();

    return () => {
      cancelled = true;
    };
  }, []);

  async function handleAuthSubmit(event) {
    event.preventDefault();
    setAuthLoading(true);
    setAuthError("");

    try {
      if (authMode === "register") {
        await apiRequest("/api/v1/auth/register", {
          method: "POST",
          body: JSON.stringify({
            full_name: fullName.trim(),
            email: email.trim(),
            password,
          }),
        });
      }

      const result = await apiRequest("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: email.trim(),
          password,
        }),
      });

      sessionStorage.setItem("access_token", result.access_token);
      setAuthUser(result.user);
      setPassword("");
      setFullName("");
      setPage("dashboard");
      await loadDashboard();
    } catch (err) {
      setAuthError(err.message);
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleLogout() {
    setAuthLoading(true);

    try {
      await apiRequest("/api/v1/auth/logout", { method: "POST" });
    } catch (err) {
      console.error("Logout request failed:", err.message);
    } finally {
      sessionStorage.removeItem("access_token");
      setAuthUser(null);
      setWorkflows([]);
      setAgents([]);
      setSelectedWorkflow(null);
      setPage("dashboard");
      setError("");
      setNotice("");
      setAuthError("");
      setAuthLoading(false);
    }
  }

  async function submitTask(event) {
    event.preventDefault();

    if (!task.trim()) return;

    let availableOptions = [];

    if (decisionOptions.trim()) {
      try {
        availableOptions = JSON.parse(decisionOptions);

        if (!Array.isArray(availableOptions)) {
          throw new Error("Options must be a JSON array.");
        }
      } catch (err) {
        setError(`Invalid decision options JSON: ${err.message}`);
        return;
      }
    }

    setLoading(true);
    setError("");
    setNotice("");

    try {
      const result = await apiRequest("/api/v1/workflows", {
        method: "POST",
        body: JSON.stringify({
          task_id: `TASK-${Date.now()}`,
          user_request: task.trim(),
          context: availableOptions.length > 0
            ? { available_options: availableOptions }
            : {},
          session_id: `SESSION-${Date.now()}`,
          workflow_type: "business_analysis",
          max_retries: Number(maxRetries),
        }),
      });

      setNotice(`Workflow submitted. ID: ${result.workflow_id}`);
      setTask("");
      const detail = await apiRequest(
        `/api/v1/workflows/${result.workflow_id}/detail`
      );
      setSelectedWorkflow(detail);
      setPage("monitor");
      await loadDashboard();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function openWorkflow(workflowId) {
    setLoading(true);
    setError("");

    try {
      const result = await apiRequest(
        `/api/v1/workflows/${workflowId}/detail`
      );
      setSelectedWorkflow(result);
      setPage("monitor");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function submitApproval(decision) {
    if (!selectedWorkflow) return;

    setLoading(true);
    setError("");
    setNotice("");

    try {
      const result = await apiRequest(
        `/api/v1/workflows/${selectedWorkflow.workflow_id}/approval`,
        {
          method: "POST",
          body: JSON.stringify({
            decision,
            comment: "",
            approver: "operator",
          }),
        }
      );

      setSelectedWorkflow(result);
      setNotice(`Workflow ${decision}.`);
      await loadDashboard();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function cancelWorkflow() {
    if (!selectedWorkflow) return;

    setLoading(true);
    setError("");

    try {
      const result = await apiRequest(
        `/api/v1/workflows/${selectedWorkflow.workflow_id}/cancel`,
        { method: "POST" }
      );

      setSelectedWorkflow(result);
      setNotice("Workflow cancellation request completed.");
      await loadDashboard();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const completedCount = workflows.filter(
    (item) => item.status === "completed"
  ).length;

  const failedCount = workflows.filter(
    (item) => item.status === "failed"
  ).length;

  const approvalCount = workflows.filter(
    (item) => item.status === "waiting_for_approval"
  ).length;

  const menuItems = [
    { id: "dashboard", label: "Dashboard", icon: "⌂" },
    { id: "new-task", label: "New Task", icon: "+" },
    { id: "workflows", label: "Workflows", icon: "▤" },
    { id: "agents", label: "AI Agents", icon: "◈" },
    { id: "monitor", label: "Workflow Monitor", icon: "◎" },
  ];

  if (authChecking) {
    return (
      <div className="auth-screen">
        <div className="auth-card">
          <div className="brand-icon">A</div>
          <h1>AgentFlow</h1>
          <p>Checking your login session...</p>
        </div>
      </div>
    );
  }

  if (!authUser) {
    return (
      <div className="auth-screen">
        <section className="auth-card">
          <div className="brand-icon">A</div>
          <h1>AgentFlow</h1>
          <p className="auth-subtitle">AI Agent Coordination Engine</p>

          <h2>{authMode === "login" ? "Welcome Back" : "Create Your Account"}</h2>
          <p>
            {authMode === "login"
              ? "Sign in to access your AI workspace."
              : "Register to start coordinating your AI agents."}
          </p>

          {authError && <div className="alert error-alert">{authError}</div>}

          <form onSubmit={handleAuthSubmit}>
            {authMode === "register" && (
              <>
                <label htmlFor="auth-full-name">Full Name</label>
                <input
                  id="auth-full-name"
                  type="text"
                  value={fullName}
                  onChange={(event) => setFullName(event.target.value)}
                  placeholder="Enter your full name"
                  minLength={2}
                  maxLength={120}
                  required
                />
              </>
            )}

            <label htmlFor="auth-email">Email Address</label>
            <input
              id="auth-email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="Enter your email"
              autoComplete="email"
              required
            />

            <label htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Enter your password"
              minLength={authMode === "register" ? 8 : 1}
              maxLength={128}
              autoComplete={authMode === "login" ? "current-password" : "new-password"}
              required
            />

            <button
              className="primary-button auth-submit"
              type="submit"
              disabled={authLoading}
            >
              {authLoading
                ? "Please wait..."
                : authMode === "login" ? "Sign In" : "Create Account"}
            </button>
          </form>

          <p className="auth-switch">
            {authMode === "login"
              ? "Don't have an account?"
              : "Already have an account?"}
            {" "}
            <button
              type="button"
              className="auth-link"
              onClick={() => {
                setAuthMode(authMode === "login" ? "register" : "login");
                setAuthError("");
              }}
            >
              {authMode === "login" ? "Register" : "Sign In"}
            </button>
          </p>
        </section>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">A</div>
          <div>
            <h2>AgentFlow</h2>
            <span>Coordination Engine</span>
          </div>
        </div>

        <p className="menu-heading">WORKSPACE</p>

        <nav>
          {menuItems.map((item) => (
            <button
              key={item.id}
              className={`nav-item ${page === item.id ? "active" : ""}`}
              onClick={() => {
                setPage(item.id);
                setError("");
                setNotice("");
                if (item.id === "dashboard" || item.id === "workflows") {
                  loadDashboard();
                }
              }}
            >
              <span className="nav-icon">{item.icon}</span>
              {item.label}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="connection-indicator">
            <span className={`status-dot ${health === "healthy" ? "online" : ""}`} />
            <div>
              <strong>Backend API</strong>
              <small>{health === "healthy" ? "Connected" : health}</small>
            </div>
          </div>
          <small className="version-text">AI Agent Engine · v1.0</small>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div>
            <span className="breadcrumb">Workspace / </span>
            <strong>
              {menuItems.find((item) => item.id === page)?.label || "Workflow Monitor"}
            </strong>
          </div>

          <div className="topbar-actions">
            <div className="user-info">
              <strong>{authUser.full_name}</strong>
              <small>{authUser.email}</small>
            </div>

            <button className="refresh-button" onClick={loadDashboard}>
              Refresh
            </button>

            <button
              className="logout-button"
              onClick={handleLogout}
              disabled={authLoading}
            >
              Logout
            </button>
          </div>
        </header>

        <div className="page-content">
          {error && <div className="alert error-alert">{error}</div>}
          {notice && <div className="alert success-alert">{notice}</div>}

          {page === "dashboard" && (
            <>

              <section className="command-hero">
                <div className="hero-content">
                  <span className="hero-eyebrow">
                    ✦ AGENTFLOW INTELLIGENCE PLATFORM
                  </span>
                  <h1>
                    Your AI workforce.
                    <br />
                    <span>One command center.</span>
                  </h1>
                  <p>
                    Coordinate intelligent agents, execute complex workflows,
                    and turn business tasks into actionable decisions.
                  </p>
                  <div className="hero-actions">
                    <button
                      className="primary-button"
                      onClick={() => setPage("new-task")}
                    >
                      + Launch a Workflow
                    </button>
                    <span className="hero-status">
                      <span className={`status-dot ${health === "healthy" ? "online" : ""}`} />
                      System {health === "healthy" ? "Operational" : health}
                    </span>
                  </div>
                </div>
                <div className="hero-visual">
                  <div className="hero-orbit orbit-one" />
                  <div className="hero-orbit orbit-two" />
                  <div className="hero-core">A</div>
                  <span className="orbit-node node-one">M1</span>
                  <span className="orbit-node node-two">M4</span>
                  <span className="orbit-node node-three">M5</span>
                  <span className="orbit-node node-four">M7</span>
                </div>
              </section>

              <div className="stats-grid">
                <StatCard title="Total Workflows" value={workflows.length} icon="▤" />
                <StatCard title="Completed" value={completedCount} icon="✓" />
                <StatCard title="Failed" value={failedCount} icon="!" />
                <StatCard title="Awaiting Approval" value={approvalCount} icon="◷" />
              </div>

              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <h2>Recent Workflows</h2>
                    <p>Your latest workflow executions</p>
                  </div>
                  <button className="text-button" onClick={() => setPage("workflows")}>
                    View all →
                  </button>
                </div>
                <WorkflowTable workflows={workflows.slice(0, 6)} onOpen={openWorkflow} />
              </section>

              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <h2>Agent Overview</h2>
                    <p>Registered agents in your coordination engine</p>
                  </div>
                  <button className="text-button" onClick={() => setPage("agents")}>
                    View agents →
                  </button>
                </div>
                <AgentGrid agents={agents.slice(0, 6)} />
              </section>
            </>
          )}

          {page === "new-task" && (
            <section className="form-panel">
              <div className="page-heading workflow-page-heading">
                <div>
                  <h1>Create New Workflow</h1>
                  <p>Submit a task for coordinated AI agent execution.</p>
                </div>
              </div>

              <form onSubmit={submitTask}>
                <label htmlFor="task">What should the AI agents do?</label>
                <textarea
                  id="task"
                  rows="7"
                  placeholder="Example: Analyze the sales performance of a small business, identify problems, and recommend practical improvements."
                  value={task}
                  onChange={(event) => setTask(event.target.value)}
                  required
                />

                <label htmlFor="decisionOptions">
                  Decision Options (optional JSON)
                </label>
                <textarea
                  id="decisionOptions"
                  rows="7"
                  placeholder={'[\n  {"name": "Option A", "cost": 5000, "benefit": 8, "risk": 4},\n  {"name": "Option B", "cost": 3000, "benefit": 7, "risk": 3}\n]'}
                  value={decisionOptions}
                  onChange={(event) => setDecisionOptions(event.target.value)}
                />
                <p className="muted-label">
                  Enter options as JSON. Cost, benefit, and risk must be justified numerical values.
                </p>

                <label htmlFor="retries">Maximum retries</label>
                <select
                  id="retries"
                  value={maxRetries}
                  onChange={(event) => setMaxRetries(event.target.value)}
                >
                  {[0, 1, 2, 3, 4, 5].map((number) => (
                    <option key={number} value={number}>{number}</option>
                  ))}
                </select>

                <div className="form-actions">
                  <button
                    type="button"
                    className="secondary-button"
                    onClick={() => setPage("dashboard")}
                  >
                    Cancel
                  </button>
                  <button className="primary-button" disabled={loading || !task.trim()}>
                    {loading ? "Submitting..." : "Run AI Workflow →"}
                  </button>
                </div>
              </form>
            </section>
          )}

          {page === "workflows" && (
            <>
              <div className="page-heading workflow-page-heading">
                <div>
                  <h1>Workflow History</h1>
                  <p>Review previous tasks and their execution status.</p>
                </div>
                <button className="primary-button" onClick={() => setPage("new-task")}>
                  + New Workflow
                </button>
              </div>
              <section className="panel workflow-history-panel">
                <WorkflowTable workflows={workflows} onOpen={openWorkflow} />
              </section>
            </>
          )}

          {page === "agents" && (
            <>
              <div className="page-heading agents-page-heading">
                <div>
                  <h1>AI Agents</h1>
                  <p>Explore the specialized agents registered in your system.</p>
                </div>
              </div>
              <section className="panel agents-grid-panel">
                <AgentGrid agents={agents} />
              </section>
            </>
          )}

          {page === "monitor" && (
            <WorkflowMonitor
              workflow={selectedWorkflow}
              loading={loading}
              onApprove={() => submitApproval("approved")}
              onReject={() => submitApproval("rejected")}
              onCancel={cancelWorkflow}
              onRefresh={() =>
                selectedWorkflow && openWorkflow(selectedWorkflow.workflow_id)
              }
            />
          )}
        </div>
      </main>
    </div>
  );
}

function StatCard({ title, value, icon }) {
  return (
    <div className="stat-card">
      <div className="stat-icon">{icon}</div>
      <div>
        <p>{title}</p>
        <h2>{value}</h2>
      </div>
    </div>
  );
}

function WorkflowTable({ workflows, onOpen }) {
  if (!workflows.length) {
    return <div className="empty-state">No workflows found. Create your first workflow.</div>;
  }

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Workflow ID</th>
            <th>Task</th>
            <th>Status</th>
            <th>Agents</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {workflows.map((workflow) => (
            <tr key={workflow.workflow_id}>
              <td className="id-cell">{workflow.workflow_id}</td>
              <td className="task-cell">
                <span title={workflow.user_request || workflow.task_id || "Workflow"}>
                  {workflow.user_request || workflow.task_id || "Workflow"}
                </span>
              </td>
              <td><StatusBadge status={workflow.status} /></td>
              <td>{workflow.agents_executed?.length || 0}</td>
              <td>
                <button className="text-button" onClick={() => onOpen(workflow.workflow_id)}>
                  Details →
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AgentGrid({ agents }) {
  if (!agents.length) {
    return <div className="empty-state">No agent information available.</div>;
  }

  return (
    <div className="agent-grid">
      {agents.map((agent) => (
        <div className="agent-card" key={agent.name}>
          <div className="agent-avatar">◈</div>
          <div>
            <h3>{agent.name}</h3>
            <p>{agent.role}</p>
            <span className="agent-status">{agent.status || "ready"}</span>
          </div>
        </div>
      ))}
    </div>
  );
}

function StatusBadge({ status }) {
  return (
    <span className={`status-badge status-${status || "pending"}`}>
      {(status || "pending").replaceAll("_", " ")}
    </span>
  );
}

function WorkflowMonitor({ workflow, loading, onApprove, onReject, onCancel, onRefresh }) {
  if (!workflow) {
    return (
      <section className="panel empty-state">
        <h2>No workflow selected</h2>
        <p>Choose a workflow from Workflow History to inspect its execution.</p>
      </section>
    );
  }

  const outputSections = [
    ["Plan", workflow.plan],
    ["Research Results", workflow.research_result],
    ["Analysis Results", workflow.analysis_result],
    ["Decision Results", workflow.decision_result],
    ["Execution Results", workflow.execution_result],
    ["Final Result", workflow.final_result],
    ["Agent Outputs", workflow.agent_outputs],
    ["Error Details", workflow.error],
  ];

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Workflow Monitor</h1>
          <p>Workflow ID: {workflow.workflow_id}</p>
        </div>
        <button className="secondary-button" onClick={onRefresh} disabled={loading}>
          ↻ Reload details
        </button>
      </div>

      <section className="panel monitor-summary monitor-summary-panel">
        <div>
          <p className="muted-label">CURRENT STATUS</p>
          <StatusBadge status={workflow.status} />
        </div>
        <div>
          <p className="muted-label">AGENTS EXECUTED</p>
          <strong>{workflow.agents_executed?.length || 0}</strong>
        </div>
        <div>
          <p className="muted-label">CURRENT AGENT</p>
          <strong>{workflow.current_agent || "—"}</strong>
        </div>
        <div>
          <p className="muted-label">RETRIES</p>
          <strong>{workflow.retry_count ?? 0}</strong>
        </div>
      </section>

      <section className="panel">
        <h2>Task Description</h2>
        <p>{workflow.user_request || "No task description available."}</p>
      </section>

      {workflow.status === "waiting_for_approval" && (
        <section className="panel approval-panel">
          <h2>Human Approval Required</h2>
          <p>Review the workflow before allowing it to continue.</p>
          <div className="form-actions">
            <button className="primary-button" onClick={onApprove} disabled={loading}>
              Approve
            </button>
            <button className="danger-button" onClick={onReject} disabled={loading}>
              Reject
            </button>
          </div>
        </section>
      )}

      {["pending", "running", "waiting_for_approval"].includes(workflow.status) && (
        <section className="panel">
          <button className="danger-button" onClick={onCancel} disabled={loading}>
            Cancel Workflow
          </button>
        </section>
      )}

      {outputSections.map(([title, data]) => (
        data && Object.keys(data).length > 0 && (
          <section className="panel" key={title}>
            <h2>{title}</h2>
            <pre className="json-output">{JSON.stringify(data, null, 2)}</pre>
          </section>
        )
      ))}
    </>
  );
}

export default App;
