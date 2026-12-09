export type Role = "SUPER_ADMIN" | "ADMIN" | "FORMATEUR" | "ETUDIANT";

export interface User {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  role: Role;
  avatar: string | null;
  preferred_language: string;
  show_in_leaderboard: boolean;
  bio: string;
  date_joined: string;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
  unread_count?: number;
}

export interface SiteSettings {
  academy_name: string;
  slogan: string;
  logo: string | null;
  primary_color: string;
  secondary_color: string;
  contact_email: string;
  contact_phone: string;
  address: string;
  social_links: Record<string, string>;
  enabled_languages: string[];
  default_language: string;
  registrations_open: boolean;
}

export interface Legal {
  terms_of_service: string;
  privacy_policy: string;
  community_rules: string;
  legal_updated_at: string | null;
}

export interface Category { id: number; slug: string; name: string; description: string; courses_count: number }
export interface School { id: number; slug: string; name: string; description: string; disclaimer: string; icon: string; categories: Category[] }

export interface CourseCard {
  id: number;
  slug: string;
  title: string;
  summary: string;
  cover: string | null;
  level: string;
  duration_minutes: number;
  language: string;
  is_premium: boolean;
  price: string;
  currency: string;
  school: { slug: string; name: string };
  category: { slug: string; name: string };
  instructor: { id: number; full_name: string; avatar: string | null };
  lessons_count: number;
  is_enrolled: boolean;
  is_favorite: boolean;
}

export interface LessonNode { id: number; title: string; lesson_type: "VIDEO" | "TEXT" | "DOCUMENT"; duration_minutes: number; is_free: boolean; order: number; accessible: boolean }
export interface ChapterNode { id: number; title: string; order: number; lessons: LessonNode[] }
export interface ModuleNode { id: number; title: string; description: string; order: number; is_free_preview: boolean; chapters: ChapterNode[] }

export interface CourseDetail extends CourseCard {
  description: string;
  objectives: string;
  prerequisites: string;
  skills: string;
  success_criteria: string;
  published_at: string | null;
  has_full_access: boolean;
  disclaimer: string;
  modules: ModuleNode[];
}

export interface Instructor { id: number; full_name: string; bio: string; avatar: string | null; courses_count: number }
export interface Plan { id: number; name: string; description: string; price: string; currency: string; duration_days: number; schools: { slug: string; name: string }[] }
export interface FaqItem { id: number; question: string; answer: string }
export interface Testimonial { id: number; author_name: string; author_role: string; text: string }

export interface Xp { total: number; level: number; level_start: number; next_level_at: number; percent_to_next: number }

export interface Dashboard {
  greeting_name: string;
  xp: Xp;
  courses_enrolled: number;
  courses_completed: number;
  modules_completed: number;
  lessons_completed: number;
  in_progress: { id: number; slug: string; title: string; percent: number; completed: boolean; next_lesson_id: number | null }[];
  last_lesson: { lesson_id: number; title: string; viewed_at: string } | null;
  continue: { course_slug: string; course_title: string; lesson_id: number } | null;
  recommended: CourseCard[];
  notifications_unread: number;
  badges_count: number;
  certificates_count: number;
}

export interface Resource { id: number; kind: "VIDEO" | "PDF" | "IMAGE" | "DOCUMENT"; title: string; original_name: string; size_bytes: number; is_downloadable: boolean; order: number }
export interface Lesson {
  id: number;
  title: string;
  lesson_type: "VIDEO" | "TEXT" | "DOCUMENT";
  content: string;
  duration_minutes: number;
  order: number;
  is_free: boolean;
  course: { id: number; slug: string; title: string };
  resources: Resource[];
}

export interface Progress {
  course: { id: number; slug: string; title: string };
  total_lessons: number;
  completed_lessons: number;
  percent: number;
  required_assessments_pending: number;
  completed: boolean;
  modules: { id: number; title: string; total_lessons: number; completed_lessons: number; pending_required_assessments: number; completed: boolean }[];
  last_lesson_id: number | null;
  next_lesson_id: number | null;
  completed_lesson_ids: number[];
}

export interface AssessmentInfo {
  id: number;
  course_id: number;
  module_id: number | null;
  kind: "QUIZ" | "EXERCISE" | "EXAM";
  title: string;
  instructions: string;
  time_limit_minutes: number | null;
  pass_score: number;
  max_attempts: number | null;
  retake_delay_hours: number;
  is_required: boolean;
  is_free: boolean;
  correction_policy: string;
  questions_count: number;
  total_points: number;
  attempts_used: number;
  best_percent: string | null;
  passed: boolean;
  in_progress_attempt_id: number | null;
  pending_grading: boolean;
  can_start: boolean;
  blocked_reason: { code: string; detail: string; available_at?: string } | null;
  locked?: boolean;
}

export interface AttemptQuestion {
  id: number;
  kind: "SINGLE" | "MULTIPLE" | "TEXT" | "OPEN" | "FILE";
  prompt: string;
  points: number;
  order: number;
  choices: { id: number; text: string; is_correct?: boolean }[];
  answer: { choices: number[]; text: string; file: { answer_id: number; original_name: string } | null } | null;
  points_awarded?: string | null;
  is_correct?: boolean | null;
  feedback?: string;
  explanation?: string;
  accepted_answers?: string[];
}

export interface Attempt {
  id: number;
  assessment: { id: number; title: string; kind: string; pass_score: number };
  number: number;
  status: "IN_PROGRESS" | "SUBMITTED" | "GRADED";
  started_at: string;
  deadline: string | null;
  seconds_remaining: number | null;
  submitted_at: string | null;
  total_points: string;
  questions: AttemptQuestion[];
  score?: string | null;
  score_percent?: string | null;
  passed?: boolean | null;
  graded_at?: string | null;
  feedback?: string;
  corrections_visible: boolean;
}

export interface Certificate {
  identifier: string;
  course: { id: number; slug: string };
  course_title: string;
  academy_name: string;
  issued_at: string;
  score_percent: string | null;
  status: "VALID" | "REVOKED";
  verify_url: string;
}

export interface Eligibility {
  available: boolean;
  eligible: boolean;
  criteria: { code: string; label: string; met: boolean; detail: string }[];
  average_percent: string | null;
  certificate: string | null;
}

export interface AppNotification { id: number; kind: string; title: string; message: string; link: string; is_read: boolean; created_at: string }

export interface Badge { id: number; code: string; name: string; description: string; icon: string; xp_reward: number; earned: boolean; awarded_at: string | null }
export interface Gamification { xp: Xp; show_in_leaderboard: boolean; badges: Badge[] }
export interface LeaderboardEntry { rank: number; display_name: string; avatar: string | null; level: number | null; xp: number }
export interface Leaderboard { period: string; entries: LeaderboardEntry[]; me: { xp: number; rank: number | null; visible: boolean } }
export interface Challenge { id: number; title: string; description: string; metric: string; target: number; reward_xp: number; starts_at: string; ends_at: string; progress: number; completed: boolean; started: boolean }

export interface PaymentMethod { id: number; name: string; kind: string; beneficiary_name: string; account_number: string; instructions: string; extra_info: string; image: string | null }
export interface Transaction {
  id: number;
  course: { id: number; slug: string; title: string } | null;
  plan: { id: number; name: string } | null;
  amount: string;
  currency: string;
  method: { id: number; name: string };
  reference: string;
  status: "PENDING" | "CONFIRMED" | "REFUSED" | "REFUNDED" | "CANCELED";
  refusal_reason: string;
  has_proof: boolean;
  created_at: string;
}
export interface Subscription { id: number; plan: { id: number; name: string }; status: string; is_active: boolean; started_at: string; ends_at: string }

export interface Restriction { code: string; detail: string; scope: string; level: string; reason: string; until: string | null; permanent: boolean }
export interface MySanction { id: number; level: string; level_label: string; scope: string; reason_label: string; created_at: string; ends_at: string | null; is_active: boolean; lifted_at: string | null }

export interface VerifyResult {
  valid: boolean;
  status?: string;
  identifier?: string;
  student_name?: string;
  course_title?: string;
  academy_name?: string;
  issued_at?: string;
  notice?: string;
  revoked_at?: string;
  detail?: string;
}
