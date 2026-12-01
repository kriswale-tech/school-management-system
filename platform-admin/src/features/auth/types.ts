export type PlatformRole =
  | 'super_admin'
  | 'operations'
  | 'finance'
  | 'support'
  | 'curriculum'

export type PlatformUser = {
  id: string
  email: string
  first_name: string
  last_name: string
  full_name: string
  role: PlatformRole
  mfa_enabled: boolean
  is_active: boolean
  created_at: string
}

export type LoginResponse = {
  mfa_required: boolean
  mfa_token?: string
  user: PlatformUser
}

export type PlatformSettings = {
  id: string
  public_school_registration_enabled: boolean
  subscription_grace_days: number
  login_sms_enabled: boolean
  login_email_enabled: boolean
  staff_notify_sms_enabled: boolean
  staff_notify_email_enabled: boolean
  receipt_link_days: number
  report_link_days: number
  fee_schedule_link_days: number
  sms_enabled: boolean
  email_enabled: boolean
  updated_at: string
}

export type SchoolChannelPolicy = {
  school_id: string
  school_name: string
  sms_enabled: boolean
  email_enabled: boolean
  login_sms_enabled: boolean | null
  login_email_enabled: boolean | null
  staff_notify_sms_enabled: boolean | null
  staff_notify_email_enabled: boolean | null
  effective_login_channels: Array<'sms' | 'email'>
  effective_staff_channels: Array<'sms' | 'email'>
}
