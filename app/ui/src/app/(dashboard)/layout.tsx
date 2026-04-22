import Link from 'next/link';
import { LayoutDashboard, Bot, Swords, FlaskConical, ShieldAlert, ArrowRightLeft, Brain, Settings, Shield } from 'lucide-react';

const nav = [
  { href: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { href: '/agents', label: 'Agents', icon: Bot },
  { href: '/strategies', label: 'Strategies', icon: Swords },
  { href: '/backtest', label: 'Backtest', icon: FlaskConical },
  { href: '/risk', label: 'Risk', icon: ShieldAlert },
  { href: '/execution', label: 'Execution', icon: ArrowRightLeft },
  { href: '/ml', label: 'ML', icon: Brain },
  { href: '/settings', label: 'Settings', icon: Settings },
  { href: '/admin', label: 'Admin', icon: Shield },
] as const;

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen">
      <aside className="w-56 border-r border-border bg-bg-elevated sticky top-0 h-screen shrink-0 flex flex-col">
        <div className="px-5 py-5 border-b border-border">
          <div className="text-sm font-bold tracking-tight text-fg">TopStep AI Trader</div>
          <div className="text-micro text-fg-subtle uppercase tracking-wider mt-1">v0.3.0</div>
        </div>
        <nav className="flex flex-col gap-1 p-3">
          {nav.map((item) => {
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className="flex items-center gap-2 px-3 py-2 rounded-md text-sm text-fg-muted hover:text-fg hover:bg-bg-surface/50 transition-colors"
              >
                <Icon size={16} className="shrink-0" />
                {item.label}
              </Link>
            );
          })}
        </nav>
      </aside>
      <main className="flex-1 min-w-0">{children}</main>
    </div>
  );
}
