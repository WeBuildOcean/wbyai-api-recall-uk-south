"""
Data models for Recall.ai integration
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class MeetingRecord(BaseModel):
    """Meeting record stored in recall-meetings container"""
    id: str = Field(alias="id")
    meeting_id: str  # Partition key
    user_id: str  # User's email address
    client_id: str = "default"  # Organization ID
    user_email: Optional[str] = None  # Deprecated - use user_id
    bot_id: Optional[str] = None
    calendar_event_id: Optional[str] = None
    meeting_url: Optional[str] = None
    meeting_title: Optional[str] = None  # From Recall.ai meeting metadata
    meeting_platform: Optional[str] = None  # zoom, teams, meet, slack, etc.
    scheduled_start: Optional[datetime] = None
    actual_start: Optional[datetime] = None
    actual_end: Optional[datetime] = None
    status: str = "scheduled"  # scheduled, in_progress, completed, failed, cancelled
    bot_status: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        populate_by_name = True


class TranscriptRecord(BaseModel):
    """Transcript record stored in recall-transcripts container (raw transcript only)"""
    id: str
    meeting_id: str  # Partition key
    bot_id: str
    user_id: str  # User's email address
    client_id: str = "default"  # Organization ID
    user_email: Optional[str] = None  # Deprecated - use user_id
    transcript_data: List[Dict[str, Any]]  # Raw transcript from Recall.ai
    participants: Optional[List[str]] = None
    duration_seconds: Optional[int] = None
    word_count: Optional[int] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        populate_by_name = True


class UserRecord(BaseModel):
    """User record stored in recall-users container"""
    id: str  # user_id (email)
    user_id: str  # Partition key - user's email address
    client_id: str = "default"  # Organization ID
    calendar_id: Optional[str] = None  # Recall calendar ID
    calendar_provider: Optional[str] = None  # google_calendar or microsoft_outlook
    oauth_refresh_token: Optional[str] = None
    calendar_connected: bool = False
    default_bot_config: Optional[Dict[str, Any]] = None
    slack_team_ids: List[str] = Field(default_factory=list)
    preferences: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        populate_by_name = True


class AITemplate(BaseModel):
    """AI extraction template stored in recall-templates container"""
    id: str
    user_id: str  # Partition key - user's email address
    client_id: str = "default"  # Organization ID
    template_name: str
    template_description: Optional[str] = None
    prompt: str
    model: str = "gpt-5-2025-08-07"  # Fixed model - OpenAI's latest
    temperature: float = 1.0  # Fixed temperature
    output_format: str = "json"  # json or text
    is_active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        populate_by_name = True


class PreprocessedRecord(BaseModel):
    """Preprocessed transcript record stored in recall-preprocessed container"""
    id: str
    meeting_id: str  # Partition key
    bot_id: str
    user_id: str  # User's email address
    client_id: str = "default"  # Organization ID
    semantic_input: Dict[str, Any]  # Semantic schema for AI extraction
    behavioral_input: Dict[str, Any]  # Behavioral schema for analysis
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    class Config:
        populate_by_name = True


class BotConfig(BaseModel):
    """Configuration for Recall.ai bot matching Create Bot API schema"""
    bot_name: str = "WebuildYourAI - AI Transcription"
    recording_mode: str = "speaker_view"
    automatic_leave: Dict[str, Any] = Field(
        default_factory=lambda: {
            "waiting_room_timeout": 600,
            "noone_joined_timeout": 600
        }
    )
    recording_config: Dict[str, Any] = Field(
        default_factory=lambda: {
            "transcript": {
                "provider": {
                    "meeting_captions": {}
                }
            },
            "meeting_metadata": {}  # Enable meeting metadata capture
        }
    )


class ActionItemStatusRecord(BaseModel):
    """Action item completion status from email intelligence scanning"""
    id: str
    meeting_id: str  # Partition key
    user_id: str
    action_item_task: str
    action_item_assignee: str
    status: str  # completed, in_progress, open, overdue
    confidence: float
    evidence_summary: Optional[str] = None
    evidence_email_subject: Optional[str] = None
    evidence_date: Optional[str] = None
    last_scanned_at: datetime = Field(default_factory=datetime.utcnow)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True


class EmailIntelligenceSettings(BaseModel):
    """Email intelligence opt-in settings for action item completion detection"""
    enabled: bool = False
    scan_frequency_hours: int = 12
    mail_read_consented: bool = False


class BriefingPackContent(BaseModel):
    """Briefing pack content for pre-meeting preparation"""
    previous_meetings: List[Dict[str, Any]] = Field(default_factory=list)
    open_action_items: List[Dict[str, Any]] = Field(default_factory=list)
    completed_action_items: List[Dict[str, Any]] = Field(default_factory=list)
    pending_decisions: List[Dict[str, Any]] = Field(default_factory=list)
    suggested_agenda: List[str] = Field(default_factory=list)
    smart_scheduling_suggestions: Optional[Dict[str, Any]] = None
    email_intelligence_summary: Optional[Dict[str, Any]] = None


class MeetingPrepRecord(BaseModel):
    """Meeting preparation record stored in recall-meeting-prep container"""
    id: str  # Format: prep_{meeting_id}
    meeting_id: str  # Partition key
    user_id: str  # User's email address
    client_id: str = "default"
    scheduled_start: Optional[datetime] = None
    participants: List[str] = Field(default_factory=list)
    briefing_pack: Optional[Dict[str, Any]] = None
    questionnaire: Optional[Dict[str, Any]] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True


class MeetingPrepSettings(BaseModel):
    """Meeting preparation settings within user preferences"""
    enabled: bool = True
    briefing_timing_hours: int = 24  # Send briefing N hours before meeting
    email_notifications: bool = True
    include_historical_context: bool = True
    auto_generate_agenda: bool = True
    smart_scheduling_enabled: bool = True


class PostMeetingEmailSettings(BaseModel):
    """Post-meeting email settings within user preferences"""
    enabled: bool = True
    send_to_all_participants: bool = True
    personalize_action_items: bool = True
    include_full_transcript: bool = False


class EmailDeliveryRecord(BaseModel):
    """Email delivery tracking record"""
    id: str
    meeting_id: str
    recipient_email: str
    email_type: str  # briefing_pack, post_meeting_summary, questionnaire
    sent_at: Optional[datetime] = None
    delivery_status: str = "pending"  # pending, sent, failed, bounced
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class QuestionnaireQuestion(BaseModel):
    """Single questionnaire question"""
    question_id: str
    question_text: str
    question_type: str = "text"  # text, multiple_choice, rating
    options: Optional[List[str]] = None  # For multiple_choice questions


class QuestionnaireResponse(BaseModel):
    """Participant's response to questionnaire"""
    participant_email: str
    submitted_at: datetime
    responses: Dict[str, Any]  # question_id -> answer mapping


class Questionnaire(BaseModel):
    """Pre-meeting questionnaire structure"""
    created_at: datetime
    sent_at: Optional[datetime] = None
    questions: List[QuestionnaireQuestion]
    responses: List[QuestionnaireResponse] = Field(default_factory=list)
    aggregated_brief: Optional[str] = None
    aggregated_at: Optional[datetime] = None
    questionnaire_url: str


class SmartSchedulingAnalysis(BaseModel):
    """Advanced scheduling analysis results"""
    scheduled_time: str
    day_of_week: str
    hour: int
    warnings: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    optimal_time: bool
    timezone_considerations: Optional[Dict[str, Any]] = None
    workload_analysis: Optional[Dict[str, Any]] = None
    fatigue_risk: bool = False
    conflicts_detected: int = 0
    historical_patterns: Optional[Dict[str, Any]] = None
