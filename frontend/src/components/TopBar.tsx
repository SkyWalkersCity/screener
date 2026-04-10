import { useAuth } from "../auth";

export default function TopBar() {
  const { logout } = useAuth();

  return (
    <header className="topbar">
      <div className="topbar-logo">
        <div className="logo-icon">S</div>
        Screener
      </div>
      <div className="topbar-spacer" />
      <button className="btn-signout" onClick={logout}>
        Sign out
      </button>
    </header>
  );
}
