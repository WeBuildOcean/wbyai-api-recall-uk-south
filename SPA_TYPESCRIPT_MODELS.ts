/**
 * TypeScript Type Definitions for Meeting Agents
 *
 * These interfaces match the backend Python Pydantic models
 * Use these for type safety in your React/Vue/Angular SPA
 */

// ============================================================================
// PHASE 1: Meeting Preparation Agent - Briefing Pack
// ============================================================================

export interface BriefingPackResponse {
  success: boolean
  meeting_id: string
  user_id: string
  participants: string[]
  scheduled_start: string // ISO datetime
  briefing_pack: BriefingPackContent
  created_at: string // ISO datetime
  updated_at: string // ISO datetime
}

export interface BriefingPackContent {
  previous_meetings: PreviousMeeting[]
  open_action_items: OpenActionItem[]
  pending_decisions: PendingDecision[]
  suggested_agenda: string[]
  smart_scheduling_suggestions: SmartSchedulingSuggestions | null
}

export interface PreviousMeeting {
  meeting_id: string
  date: string // ISO datetime
  title: string
  executive_summary: string
  open_action_items_count: number
  participants?: string[]
  duration_minutes?: number
}

export interface OpenActionItem {
  task: string
  assignee: string
  due_date: string | null // ISO datetime
  priority: 'high' | 'medium' | 'low'
  from_meeting_id: string
  from_meeting_date: string // ISO datetime
  from_meeting_title?: string
  status: 'open' | 'overdue'
}

export interface PendingDecision {
  decision: string
  rationale: string
  decision_maker: string | null
  from_meeting_id: string
  from_meeting_date: string // ISO datetime
  context?: string
}

export interface SmartSchedulingSuggestions {
  typical_meeting_time: string // e.g., "14:00"
  average_duration_minutes: number
  participant_overlap: number
  meeting_frequency?: string // e.g., "2x per month"
  recommendation: string
}

// ============================================================================
// PHASE 1: AI Agenda Suggestion
// ============================================================================

export interface AgendaSuggestionRequest {
  user_id: string
  participants: string[]
  meeting_context?: {
    title: string
    description?: string
    duration_minutes?: number
  }
}

export interface AgendaSuggestionResponse {
  success: boolean
  suggested_agenda: string[]
  context: {
    previous_meetings_count: number
    open_action_items_count: number
    pending_decisions_count: number
    generated_at: string // ISO datetime
  }
}

// ============================================================================
// PHASE 2: Pre-Meeting Questionnaire System
// ============================================================================

export interface QuestionnaireCreateRequest {
  user_id: string
  questions: QuestionnaireQuestion[]
}

export interface QuestionnaireQuestion {
  question_id: string
  question_text: string
  question_type: 'text' | 'multiple_choice' | 'rating'
  options?: string[] // For multiple_choice type
}

export interface QuestionnaireCreateResponse {
  success: boolean
  message: string
  questionnaire_url: string
  meeting_id: string
  emails_sent: number
  participants: string[]
}

export interface QuestionnaireResponseRequest {
  participant_email: string
  responses: Record<string, any> // question_id -> answer
}

export interface QuestionnaireResponseResponse {
  success: boolean
  message: string
  response_count: number
  total_participants: number
  response_rate: number
  aggregated_brief?: string // Available when 50%+ responses received
}

export interface QuestionnaireGetResponse {
  success: boolean
  meeting_id: string
  questionnaire: Questionnaire
}

export interface Questionnaire {
  created_at: string // ISO datetime
  sent_at: string | null // ISO datetime
  questions: QuestionnaireQuestion[]
  responses: QuestionnaireResponse[]
  aggregated_brief: string | null
  aggregated_at: string | null // ISO datetime
  questionnaire_url: string
}

export interface QuestionnaireResponse {
  participant_email: string
  submitted_at: string // ISO datetime
  responses: Record<string, any> // question_id -> answer
}

// ============================================================================
// PHASE 2: Advanced Smart Scheduling Analysis
// ============================================================================

export interface SmartSchedulingAnalysis {
  scheduled_time: string // ISO datetime
  day_of_week: string
  hour: number
  warnings: string[]
  recommendations: string[]
  optimal_time: boolean
  fatigue_risk: boolean
  conflicts_detected: number
  timezone_considerations: TimezoneAnalysis | null
  workload_analysis: WorkloadAnalysis | null
  historical_patterns: HistoricalPatterns | null
}

export interface TimezoneAnalysis {
  participant_timezones: Record<string, number> // timezone -> participant count
  meeting_time_by_timezone: Record<string, string> // timezone -> local time
  warnings: string[]
  recommendations: string[]
}

export interface WorkloadAnalysis {
  meetings_per_day: Record<string, number> // date -> meeting count
  overloaded_days: string[] // dates with 4+ meetings
  average_daily_meetings: number
  context_switching_risk: boolean
  recommendations: string[]
}

export interface HistoricalPatterns {
  typical_meeting_time: string // e.g., "15:00"
  average_duration_minutes: number
  meeting_frequency: string // e.g., "2x per month"
  participant_overlap_count: number
  last_meeting_date: string | null // ISO datetime
  total_meetings_analyzed: number
}

// ============================================================================
// PHASE 1: Post-Meeting Email Settings (User Preferences)
// ============================================================================

export interface UserSettings {
  user_id: string
  client_id: string
  settings: {
    meeting_prep: MeetingPrepSettings
    post_meeting_emails: PostMeetingEmailSettings
    anonymisation?: boolean
    default_template_id?: string
  }
  created_at: string // ISO datetime
  updated_at: string // ISO datetime
}

export interface MeetingPrepSettings {
  enabled: boolean
  briefing_timing_hours: number // Default: 24
  email_notifications: boolean
  include_historical_context: boolean
  auto_generate_agenda: boolean
  smart_scheduling_enabled?: boolean
}

export interface PostMeetingEmailSettings {
  enabled: boolean
  send_to_all_participants: boolean
  personalize_action_items: boolean
  include_full_transcript?: boolean
}

export interface SettingsUpdateRequest {
  user_id: string
  settings: Partial<UserSettings['settings']>
}

export interface SettingsUpdateResponse {
  success: boolean
  message: string
  user_id: string
}

// ============================================================================
// Email Delivery Tracking (Optional - for Email History Viewer)
// ============================================================================

export interface EmailDeliveryRecord {
  id: string
  meeting_id: string
  recipient_email: string
  recipient_name?: string
  email_type: 'briefing_pack' | 'post_meeting_summary' | 'questionnaire'
  sent_at: string | null // ISO datetime
  delivery_status: 'pending' | 'sent' | 'delivered' | 'failed' | 'bounced'
  error_message: string | null
  retry_count?: number
  created_at: string // ISO datetime
}

export interface EmailHistoryResponse {
  success: boolean
  meeting_id: string
  emails: EmailDeliveryRecord[]
  total_sent: number
  total_delivered: number
  total_failed: number
}

// ============================================================================
// Common Response Types
// ============================================================================

export interface ApiError {
  success: false
  error: string
  details?: string
  status_code?: number
}

export interface ApiSuccessResponse<T = any> {
  success: true
  data?: T
  message?: string
}

export type ApiResponse<T = any> = ApiSuccessResponse<T> | ApiError

// ============================================================================
// Helper Types
// ============================================================================

export type Priority = 'high' | 'medium' | 'low'
export type EmailType = 'briefing_pack' | 'post_meeting_summary' | 'questionnaire'
export type DeliveryStatus = 'pending' | 'sent' | 'delivered' | 'failed' | 'bounced'
export type QuestionType = 'text' | 'multiple_choice' | 'rating'

// ============================================================================
// API Client Configuration
// ============================================================================

export interface ApiConfig {
  baseUrl: string
  functionKey?: string
  timeout?: number
}

export const DEFAULT_API_CONFIG: ApiConfig = {
  baseUrl: process.env.REACT_APP_API_URL || 'https://sandbox-recall-uksouth.azurewebsites.net/api',
  timeout: 30000, // 30 seconds
}

// ============================================================================
// API Endpoints (for reference)
// ============================================================================

export const API_ENDPOINTS = {
  // Phase 1: Meeting Preparation Agent
  getBriefingPack: (meetingId: string) => `/prep/briefing/${meetingId}`,
  suggestAgenda: () => `/prep/agenda-suggest`,

  // Phase 2: Questionnaire System
  createQuestionnaire: (meetingId: string) => `/prep/questionnaire/${meetingId}`,
  submitQuestionnaireResponse: (meetingId: string) => `/prep/questionnaire/${meetingId}/respond`,
  getQuestionnaire: (meetingId: string) => `/prep/questionnaire/${meetingId}`,

  // User Settings
  getSettings: (userId: string) => `/settings/${userId}`,
  updateSettings: (userId: string) => `/settings/${userId}`,

  // Email History (if implemented)
  getEmailHistory: (meetingId: string) => `/prep/email-history/${meetingId}`,
} as const

// ============================================================================
// Example Usage in React Component
// ============================================================================

/*
import { BriefingPackResponse, AgendaSuggestionRequest } from './types'

// Fetch briefing pack
const fetchBriefingPack = async (meetingId: string, userId: string): Promise<BriefingPackResponse> => {
  const response = await fetch(
    `${API_CONFIG.baseUrl}/prep/briefing/${meetingId}?user_id=${userId}`,
    {
      headers: {
        'Content-Type': 'application/json',
        'x-functions-key': API_CONFIG.functionKey || '',
      },
    }
  )

  if (!response.ok) {
    throw new Error(`API Error: ${response.status}`)
  }

  return response.json()
}

// Request AI agenda
const suggestAgenda = async (request: AgendaSuggestionRequest) => {
  const response = await fetch(
    `${API_CONFIG.baseUrl}/prep/agenda-suggest`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'x-functions-key': API_CONFIG.functionKey || '',
      },
      body: JSON.stringify(request),
    }
  )

  if (!response.ok) {
    throw new Error(`API Error: ${response.status}`)
  }

  return response.json()
}
*/

// ============================================================================
// Validation Helpers (Optional)
// ============================================================================

export const validateEmail = (email: string): boolean => {
  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
  return emailRegex.test(email)
}

export const validateQuestionnaireResponse = (
  responses: Record<string, any>,
  questions: QuestionnaireQuestion[]
): boolean => {
  // Check all required questions have responses
  const requiredQuestionIds = questions.map(q => q.question_id)
  return requiredQuestionIds.every(id => {
    const answer = responses[id]
    return answer !== undefined && answer !== null && answer !== ''
  })
}

export const formatDateTime = (isoString: string): string => {
  return new Date(isoString).toLocaleString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export const calculateResponseRate = (
  responseCount: number,
  totalParticipants: number
): number => {
  if (totalParticipants === 0) return 0
  return Math.round((responseCount / totalParticipants) * 100)
}

export const isPriorityHigh = (priority: Priority): boolean => {
  return priority === 'high'
}

export const isOverdue = (dueDate: string | null): boolean => {
  if (!dueDate) return false
  return new Date(dueDate) < new Date()
}
