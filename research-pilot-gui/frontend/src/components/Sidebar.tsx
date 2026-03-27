import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard, BookOpen, FileText, FlaskConical, Compass,
  BookMarked, Quote, Settings, ChevronLeft, ChevronRight,
  Search, Target, Menu, X
} from 'lucide-react';
import { useState, useEffect } from 'react';
import QuotaBar from './QuotaBar';

const navGroups = [
  {
    label: 'DISCOVER',
    items: [
      { to: '/', icon: LayoutDashboard, label: 'Dashboard', end: true },
      { to: '/discovery', icon: Compass, label: 'Discovery' },
      { to: '/papers', icon: BookOpen, label: 'Papers' },
    ]
  },
  {
    label: 'ANALYSE',
    items: [
      { to: '/reader', icon: FileText, label: 'Reader' },
      { to: '/critic', icon: Target, label: 'Paper Critic' },
      { to: '/scout/focused', icon: Search, label: 'Focused Scout' },
    ]
  },
  {
    label: 'BUILD',
    items: [
      { to: '/experiments', icon: FlaskConical, label: 'Experiments' },
      { to: '/journal', icon: BookMarked, label: 'Journal' },
    ]
  },
  {
    label: 'OUTPUT',
    items: [
      { to: '/citations', icon: Quote, label: 'Citations' },
      { to: '/settings', icon: Settings, label: 'Settings' },
    ]
  }
];

export default function Sidebar() {
  const [collapsed, setCollapsed] = useState(
    () => localStorage.getItem('sidebar-collapsed') === 'true'
  );
  const [mobileOpen, setMobileOpen] = useState(false);

  const toggleCollapsed = () => {
    const next = !collapsed;
    setCollapsed(next);
    localStorage.setItem('sidebar-collapsed', String(next));
  };

  useEffect(() => {
    const handleResize = () => {
      if (window.innerWidth >= 768) {
        setMobileOpen(false);
      }
    };
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  const DesktopSidebar = () => (
    <div
      className={`hidden md:flex flex-col h-screen bg-base border-r border-bg-border shrink-0 transition-all duration-200 z-40 ${collapsed ? 'w-[64px]' : 'w-[220px]'}`}
    >
      <div className="flex flex-col h-[56px] justify-center px-5 border-b border-bg-border shrink-0">
        <span className="font-mono font-bold text-accent-indigo text-sm whitespace-nowrap overflow-hidden tracking-wide">
          {collapsed ? 'RP' : 'ResearchPilot'}
        </span>
        {!collapsed && (
          <span className="text-[10px] text-muted whitespace-nowrap overflow-hidden">
            Project Workspace
          </span>
        )}
      </div>

      <nav className="flex-1 py-4 overflow-y-auto space-y-4 overflow-x-hidden soft-scrollbar">
        {navGroups.map((group, i) => (
          <div key={i} className="px-3">
            {!collapsed && (
              <div className="px-3 mb-2 font-mono text-[10px] text-muted uppercase tracking-widest">
                {group.label}
              </div>
            )}
            <div className="space-y-0.5">
              {group.items.map(({ to, icon: Icon, label, end }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={end}
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3 py-2 rounded-[4px] text-sm whitespace-nowrap transition-colors duration-150 ${
                      isActive 
                        ? 'bg-elevated text-primary border-l-2 border-accent-indigo -ml-[2px] pr-2.5' 
                        : 'text-secondary hover:bg-elevated hover:text-primary border-l-2 border-transparent -ml-[2px] pr-2.5'
                    }`
                  }
                  title={collapsed ? label : undefined}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  {!collapsed && <span className="font-medium">{label}</span>}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>

      <QuotaBar collapsed={collapsed} />

      <div className="p-3 border-t border-bg-border shrink-0">
        <button
          onClick={toggleCollapsed}
          className={`flex items-center gap-2 w-full p-2 rounded-[4px] text-secondary hover:text-primary hover:bg-elevated transition-colors duration-150 ${collapsed ? 'justify-center' : 'justify-start'}`}
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <ChevronRight className="w-4 h-4" /> : (
            <>
              <ChevronLeft className="w-4 h-4" />
              <span className="text-xs font-medium">Collapse</span>
            </>
          )}
        </button>
      </div>
    </div>
  );

  const MobileHeader = () => (
    <div className="md:hidden flex items-center justify-between h-[56px] px-4 bg-base border-b border-bg-border shrink-0 w-full fixed top-0 z-30">
      <span className="font-mono font-bold text-accent-indigo text-sm tracking-wide">
        ResearchPilot
      </span>
      <button 
        onClick={() => setMobileOpen(true)}
        className="text-secondary hover:text-primary transition-colors focus:outline-none"
      >
        <Menu className="w-5 h-5" />
      </button>
    </div>
  );

  const MobileDrawer = () => (
    <>
      <div 
        className={`md:hidden fixed inset-0 bg-base/80 backdrop-blur-sm z-40 transition-opacity duration-300 ${mobileOpen ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'}`}
        onClick={() => setMobileOpen(false)}
      />
      
      <div 
        className={`md:hidden fixed inset-y-0 left-0 w-[240px] bg-base border-r border-bg-border z-50 transform transition-transform duration-300 ease-in-out flex flex-col ${mobileOpen ? 'translate-x-0' : '-translate-x-full'}`}
      >
        <div className="flex items-center justify-between h-[56px] px-5 border-b border-bg-border shrink-0">
          <div className="flex flex-col justify-center">
            <span className="font-mono font-bold text-accent-indigo text-sm whitespace-nowrap tracking-wide">
              ResearchPilot
            </span>
            <span className="text-[10px] text-muted whitespace-nowrap">
              Project Workspace
            </span>
          </div>
          <button 
            onClick={() => setMobileOpen(false)}
            className="text-muted hover:text-primary transition-colors focus:outline-none"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 py-4 overflow-y-auto space-y-4">
          {navGroups.map((group, i) => (
            <div key={i} className="px-4">
              <div className="px-2 mb-2 font-mono text-[10px] text-muted uppercase tracking-widest">
                {group.label}
              </div>
              <div className="space-y-0.5">
                {group.items.map(({ to, icon: Icon, label, end }) => (
                  <NavLink
                    key={to}
                    to={to}
                    end={end}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-3 px-2 py-2 rounded-[4px] text-sm transition-colors duration-150 ${
                        isActive 
                          ? 'bg-elevated text-primary border-l-2 border-accent-indigo -ml-[2px] pr-1.5' 
                          : 'text-secondary hover:bg-elevated hover:text-primary border-l-2 border-transparent -ml-[2px] pr-1.5'
                      }`
                    }
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span className="font-medium">{label}</span>
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>

        <QuotaBar collapsed={false} />
      </div>
    </>
  );

  return (
    <>
      <MobileHeader />
      <MobileDrawer />
      <DesktopSidebar />
      <div className="md:hidden h-[56px] shrink-0" /> {/* Spacer for mobile header */}
    </>
  );
}
