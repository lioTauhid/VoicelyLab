import type * as React from 'react';
export type IconName = 'play'|'pause'|'stop'|'trash'|'clone'|'speak'|'dub'|'transcribe'|'voices'|'models'|'settings'|'mic'|'file'|'save'|'plus'|'check'|'down'|'back'|'again'|'warn'|'more'|'chip';
export interface Voice { id: string; name: string; seed: number; seconds: number; lang: string; used: string; words: string; heard?: string; noise?: boolean }
export interface Model { id: string; name: string; speaks: 'every' | string[]; langs: string; short: string; lic: string; free: boolean; size: string; took: number; words: number; seconds: number; match: number; seed: number; ready: boolean }
export interface Run { id: string; text: string; voice: Voice; models: string[]; when: string; at?: number | null; stopped?: number | null }
export interface Segment { a: number; b: number; w: 1 | 2; o: string; t: string; long?: boolean }
export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> { variant?: 'primary' | 'link' | 'record' | 'danger'; size?: 'lg'; icon?: IconName; wide?: boolean; shortcut?: string }
export interface IconButtonProps { icon: IconName; label: string; expanded?: boolean; onClick?: () => void }
export interface PlayButtonProps { playing?: boolean; name: string; size?: 'lg'; quiet?: boolean; onClick?: () => void }
export interface WaveformProps { seed?: number; bars?: number; height?: number; tone?: 'source' | 'second' | 'live'; progress?: number | null; level?: number[]; label?: string }
export interface ClipProps { seed: number; seconds: number; name: string; bars?: number; height?: number; quiet?: boolean; size?: 'lg'; tone?: WaveformProps['tone'] }
export interface SelectProps { label: string; prefix?: string; value: string; options: string[]; onChange?: (value: string) => void }
export interface CheckProps { checked: boolean; onChange?: (checked: boolean) => void; strong?: boolean; children: React.ReactNode }
export interface SegmentedProps { label: string; value: string; options: string[]; onChange?: (value: string) => void }
export interface BadgeProps { tone?: 'good' | 'warn' | 'bad'; icon?: IconName; children: React.ReactNode }
export interface ProgressProps { value: number; label: string }
export interface MenuProps { label: string; text?: React.ReactNode; items: { name: string; danger?: boolean; onPick?: () => void }[]; open?: boolean }
export interface ConfirmProps { text: string; yes?: string; focus?: boolean; onYes?: () => void; onNo?: () => void }
export interface VoiceStageProps { voice: Voice; clean: boolean; onClean: (on: boolean) => void; onWords: (words: string) => void; onNew: () => void }
export interface ComposerProps { text: string; onText: (text: string) => void; lang: string | null; onLang: (lang: string | null) => void; speed: string; onSpeed: (speed: string) => void; samples: number; hint?: string; onGenerate: () => void; onStop?: (() => void) | null }
export interface ModelRowProps { model: Model; checked?: boolean; onChange?: (on: boolean) => void; progress?: number | null; onDownload?: () => void }
export interface SampleRowProps { n: number; model: Model; best?: boolean; progress?: number | null; stopped?: boolean; failed?: string }
export interface SampleCardProps { run: Run; open?: boolean; onToggle?: () => void; onDelete: () => void }
export interface ScriptBoothProps { lang: 'Bangla' | 'English'; onLang: (lang: string) => void; seconds: number | null; onRecord: () => void }
export interface SidebarProps { screen: string; go: (screen: string) => void; voices: Voice[]; voice: string; pick: (id: string) => void }
export interface TimelineProps { length: number; segments: Segment[]; names: [string, string]; at: number; current: number; onPick?: (index: number) => void }
