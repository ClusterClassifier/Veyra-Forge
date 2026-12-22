export interface NavItem {
  label: string;
  path: string;
  icon: string;
  section: "Operations" | "Engineering" | "System";
}

export const NAV_ITEMS: NavItem[] = [
  { label: "Dashboard", path: "/", icon: "LayoutDashboard", section: "Operations" },
  { label: "Infrastructure", path: "/infrastructure", icon: "Network", section: "Engineering" },
  { label: "Appliances", path: "/appliances", icon: "Cpu", section: "Engineering" },
  { label: "Monitoring", path: "/monitoring", icon: "Activity", section: "Operations" },
  { label: "Faults", path: "/faults", icon: "AlertTriangle", section: "Operations" },
  { label: "Electrical", path: "/electrical", icon: "Zap", section: "Engineering" },
  { label: "Events", path: "/events", icon: "ScrollText", section: "System" },
  { label: "Projects", path: "/projects", icon: "Archive", section: "System" },
  { label: "Diagnostics", path: "/diagnostics", icon: "Stethoscope", section: "System" },
  { label: "Settings", path: "/settings", icon: "Settings", section: "System" },
  { label: "Terminal", path: "/terminal", icon: "Terminal", section: "System" },

];

export const QUERY_KEYS = {
  state: ["state"] as const,
  health: ["health"] as const,
  plugins: ["plugins"] as const,
  faultCatalog: ["faultCatalog"] as const,
  archives: ["archives"] as const,
  checkpoints: ["checkpoints"] as const,
  diagnostics: ["diagnostics"] as const,
  logs: ["logs"] as const,
  commandHistory: ["commandHistory"] as const,
};

export const SPEED_PRESETS = [0.25, 0.5, 1, 2, 5, 10];
