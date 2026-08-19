'use client'

import type { LucideIcon } from 'lucide-react'
import {
  BarChart3,
  Bot,
  Boxes,
  Brain,
  Braces,
  Calculator,
  Clock3,
  CloudSun,
  Code2,
  Compass,
  Database,
  File,
  FileText,
  Flag,
  FolderSearch,
  GitBranch,
  Globe2,
  Languages,
  List,
  Mail,
  MessageSquare,
  Play,
  Puzzle,
  RefreshCw,
  Repeat2,
  Search,
  Table2,
  UserCheck,
  Volume2,
  Webhook,
  Wrench,
} from 'lucide-react'

const BLOCK_ICONS: Record<string, LucideIcon> = {
  brain: Brain,
  bot: Bot,
  'git-branch': GitBranch,
  code: Code2,
  globe: Globe2,
  play: Play,
  flag: Flag,
  webhook: Webhook,
  text: FileText,
  variable: Braces,
  repeat: Repeat2,
  iteration: RefreshCw,
  classifier: Compass,
  parallel: GitBranch,
  merge: GitBranch,
  extract: Search,
  error: Wrench,
  tool: Wrench,
  slack: MessageSquare,
  gmail: Mail,
  wecom: MessageSquare,
  clock: Clock3,
  database: Database,
  subflow: Puzzle,
  'file-search': FolderSearch,
  file: File,
  calculator: Calculator,
  weather: CloudSun,
  list: List,
  json: Braces,
  discord: MessageSquare,
  search: Search,
  languages: Languages,
  'bar-chart': BarChart3,
  'user-check': UserCheck,
  'volume-2': Volume2,
  table: Table2,
}

export function BlockIcon({
  icon,
  color,
  size = 16,
  className = '',
}: {
  icon: string
  color: string
  size?: number
  className?: string
}) {
  const Icon = BLOCK_ICONS[icon] ?? Boxes

  return (
    <span className={`workflowBlockIcon ${className}`} style={{ color }}>
      <Icon size={size} strokeWidth={2} />
    </span>
  )
}
