import type { LucideIcon } from 'lucide-react';

interface StatCardProps {
  title: string;
  value: string | number;
  icon: LucideIcon;
  footnote?: string;
  color?: 'blue' | 'green' | 'red' | 'purple' | 'cyan' | 'amber';
}

const colorClasses: Record<NonNullable<StatCardProps['color']>, string> = {
  blue: 'metric-blue',
  green: 'metric-green',
  red: 'metric-red',
  purple: 'metric-purple',
  cyan: 'metric-cyan',
  amber: 'metric-amber',
};

export default function StatCard({
  title,
  value,
  icon: Icon,
  footnote,
  color = 'blue',
}: StatCardProps) {
  return (
    <article className={`metric-card ${colorClasses[color]}`}>
      <div className="metric-top">
        <p className="metric-label">{title}</p>
        <div className="metric-icon">
          <Icon size={17} strokeWidth={1.9} />
        </div>
      </div>

      <p className="metric-value">{value}</p>
      <p className="metric-footnote">{footnote ?? 'Based on recorded inference requests'}</p>
    </article>
  );
}