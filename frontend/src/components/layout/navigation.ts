import {
  Activity,
  ListOrdered,
  MessageSquare,
  Sparkles,
  Target,
  Trophy,
  User,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  to: string;
  label: string;
  shortLabel: string;
  icon: LucideIcon;
  mobilePrimary?: boolean;
}

export const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Match Centre", shortLabel: "Match", icon: Activity, mobilePrimary: true },
  {
    to: "/commentary",
    label: "Ball-by-Ball",
    shortLabel: "Feed",
    icon: ListOrdered,
    mobilePrimary: true,
  },
  {
    to: "/predictions",
    label: "Predictions",
    shortLabel: "Predict",
    icon: Target,
    mobilePrimary: true,
  },
  {
    to: "/leaderboard",
    label: "Leaderboard",
    shortLabel: "Ranks",
    icon: Trophy,
    mobilePrimary: true,
  },
  {
    to: "/chat",
    label: "Fan Zone",
    shortLabel: "Chat",
    icon: MessageSquare,
    mobilePrimary: true,
  },
  { to: "/ask", label: "Ask the Match", shortLabel: "Ask", icon: Sparkles },
  { to: "/profile", label: "Profile & Auth", shortLabel: "Profile", icon: User },
];
