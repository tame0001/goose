export type Currency = 'USD' | 'THB' | 'EUR';

export type AccountType =
  'checking' | 'savings' | 'credit_card' | 'cash' | 'investment_cash' | 'loan';

export type PaymentStrategy = 'full_statement' | 'minimum_payment' | 'fixed_amount';

export const PAYMENT_STRATEGY_LABELS: Record<PaymentStrategy, string> = {
  full_statement: 'Full Statement',
  minimum_payment: 'Minimum Payment',
  fixed_amount: 'Fixed Amount',
};

export const PAYMENT_STRATEGY_OPTIONS: { value: PaymentStrategy; label: string }[] = [
  { value: 'full_statement', label: 'Full Statement Balance' },
  { value: 'minimum_payment', label: 'Minimum Payment' },
  { value: 'fixed_amount', label: 'Fixed Amount' },
];

export type CategoryType = 'expense' | 'income';

export type TransactionType = 'expense' | 'income' | 'transfer';

export type TransactionStatus = 'pending' | 'cleared' | 'reconciled';

export type RecurrenceFrequency =
  'daily' | 'weekly' | 'bi_weekly' | 'monthly' | 'quarterly' | 'semi_annually' | 'annually';

export type BudgetAlertLevel = 'ok' | 'warning' | 'high' | 'exceeded';

export const RECURRENCE_FREQUENCY_LABELS: Record<RecurrenceFrequency, string> = {
  daily: 'Daily',
  weekly: 'Weekly',
  bi_weekly: 'Bi-Weekly',
  monthly: 'Monthly',
  quarterly: 'Quarterly',
  semi_annually: 'Semi-Annual',
  annually: 'Annual',
};

export const RECURRENCE_FREQUENCY_OPTIONS: { value: RecurrenceFrequency; label: string }[] = [
  { value: 'daily', label: 'Daily' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'bi_weekly', label: 'Bi-Weekly' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'quarterly', label: 'Quarterly' },
  { value: 'semi_annually', label: 'Semi-Annual' },
  { value: 'annually', label: 'Annual' },
];

export const CURRENCY_OPTIONS: Currency[] = ['USD', 'THB'];

export const CURRENCY_SYMBOLS: Record<Currency, string> = {
  USD: '$',
  THB: '฿',
  EUR: '€',
};

export const ACCOUNT_TYPE_LABELS: Record<AccountType, string> = {
  checking: 'Checking',
  savings: 'Savings',
  credit_card: 'Credit Card',
  cash: 'Cash',
  investment_cash: 'Investment',
  loan: 'Debt',
};

export const ACCOUNT_TYPE_OPTIONS: { value: AccountType; label: string }[] = [
  { value: 'checking', label: 'Checking' },
  { value: 'savings', label: 'Savings' },
  { value: 'credit_card', label: 'Credit Card' },
  { value: 'cash', label: 'Cash' },
  { value: 'investment_cash', label: 'Investment' },
  { value: 'loan', label: 'Debt' },
];

export type InterestPayoutCycle = 'monthly' | 'quarterly' | 'semi_annually' | 'annually';

export const INTEREST_PAYOUT_CYCLE_LABELS: Record<InterestPayoutCycle, string> = {
  monthly: 'Monthly',
  quarterly: 'Quarterly',
  semi_annually: 'Semi-Annual',
  annually: 'Annual',
};

export const INTEREST_PAYOUT_CYCLE_OPTIONS: { value: InterestPayoutCycle; label: string }[] = [
  { value: 'monthly', label: 'Monthly' },
  { value: 'quarterly', label: 'Quarterly' },
  { value: 'semi_annually', label: 'Semi-Annual' },
  { value: 'annually', label: 'Annual' },
];

export const INTEREST_BEARING_ACCOUNT_TYPES: ReadonlySet<AccountType> = new Set<AccountType>([
  'checking',
  'savings',
  'loan',
]);

export const LIQUID_CASH_ACCOUNT_TYPES: ReadonlySet<AccountType> = new Set<AccountType>([
  'checking',
  'savings',
  'cash',
]);

export const LIABILITY_ACCOUNT_TYPES: ReadonlySet<AccountType> = new Set<AccountType>([
  'credit_card',
  'loan',
]);

export interface AccountCreateRequest {
  name: string;
  account_type: AccountType;
  institution_name?: string | null;
  account_number_last4?: string | null;
  currency: Currency;
  initial_balance: string;
  safety_buffer: string;
  target_balance?: string | null;
  warning_threshold?: string | null;
  notes?: string | null;
  interest_payout_cycle?: InterestPayoutCycle | null;
  interest_payout_day?: number | null;
  initial_interest_rate_pct?: string | null;
}

export interface AccountUpdateRequest {
  name?: string;
  institution_name?: string | null;
  account_number_last4?: string | null;
  initial_balance?: string;
  safety_buffer?: string;
  target_balance?: string | null;
  warning_threshold?: string | null;
  notes?: string | null;
  interest_payout_cycle?: InterestPayoutCycle | null;
  interest_payout_day?: number | null;
  is_active?: boolean;
}

export interface AccountInterestRateCreateRequest {
  effective_date: string;
  annual_rate_pct: string;
  notes?: string | null;
}

export interface AccountInterestRateResponse {
  id: number;
  account_id: number;
  effective_date: string;
  annual_rate_pct: string;
  notes: string | null;
  created_at: string;
}

export interface CreditCardProfileUpsertRequest {
  payment_account_id?: number | null;
  statement_close_day: number;
  payment_due_day: number;
  credit_limit?: string | null;
  apr_percentage?: string | null;
  payment_strategy: PaymentStrategy;
  fixed_payment_amount?: string | null;
  min_payment_pct: string;
  min_payment_floor: string;
}

export interface CreditCardProfileResponse {
  id: number;
  account_id: number;
  payment_account_id: number | null;
  statement_close_day: number;
  payment_due_day: number;
  credit_limit: string | null;
  apr_percentage: string | null;
  payment_strategy: PaymentStrategy;
  fixed_payment_amount: string | null;
  min_payment_pct: string;
  min_payment_floor: string;
}

export interface AccountResponse {
  id: number;
  name: string;
  account_type: AccountType;
  institution_name: string | null;
  account_number_last4: string | null;
  currency: Currency;
  safety_buffer: string;
  target_balance?: string | null;
  warning_threshold?: string | null;
  notes?: string | null;
  interest_payout_cycle?: InterestPayoutCycle | null;
  interest_payout_day?: number | null;
  initial_balance: string;
  current_balance: string;
  available_balance: string | null;
  is_active: boolean;
  created_at: string;
  credit_card_profile?: CreditCardProfileResponse | null;
  current_interest_rate_pct?: string | null;
  next_interest_payout_date?: string | null;
  interest_due_date?: string | null;
  projected_next_interest?: string | null;
  projected_annual_interest?: string | null;
}

export interface CategoryCreateRequest {
  name: string;
  parent_id?: number | null;
  category_type: CategoryType;
  icon?: string | null;
  monthly_budget?: string | null;
}

export interface CategoryUpdateRequest {
  name?: string;
  parent_id?: number | null;
  icon?: string | null;
  monthly_budget?: string | null;
}

export interface CategoryResponse {
  id: number;
  name: string;
  parent_id: number | null;
  category_type: CategoryType;
  icon: string | null;
  monthly_budget: string | null;
  is_system: boolean;
  children: CategoryResponse[];
}

export interface TransactionCreateRequest {
  account_id: number;
  destination_account_id?: number | null;
  category_id?: number | null;
  transaction_date: string;
  amount: string;
  transaction_type: TransactionType;
  status: TransactionStatus;
  payee: string;
  notes?: string | null;
}

export interface TransactionUpdateRequest {
  account_id?: number;
  destination_account_id?: number | null;
  category_id?: number | null;
  transaction_date?: string;
  amount?: string;
  transaction_type?: TransactionType;
  status?: TransactionStatus;
  payee?: string;
  notes?: string | null;
}

export interface TransactionResponse {
  id: string;
  account_id: number;
  destination_account_id: number | null;
  category_id: number | null;
  transaction_date: string;
  amount: string;
  transaction_type: TransactionType;
  status: TransactionStatus;
  payee: string;
  notes: string | null;
  recurring_rule_id?: number | null;
  scheduled_date?: string | null;
  created_at: string;
}

export interface TransactionListFilters {
  account_id?: number;
  category_id?: number;
  start_date?: string;
  end_date?: string;
  transaction_type?: TransactionType;
  status?: TransactionStatus;
  search?: string;
  limit?: number;
  offset?: number;
}

export interface CategorySummaryItem {
  category_id: number | null;
  category_name: string;
  parent_id: number | null;
  parent_name: string | null;
  icon: string | null;
  total_amount: string;
  transaction_count: number;
  share_pct: number;
}

export interface CategorySummaryResponse {
  currency: Currency;
  start_date: string;
  end_date: string;
  transaction_type: TransactionType;
  total_amount: string;
  transaction_count: number;
  items: CategorySummaryItem[];
}

export interface MonthlyBreakdownPoint {
  month: string;
  total_income: string;
  total_expense: string;
  net_cash_flow: string;
  savings_rate_pct: number | null;
}

export interface MonthlyBreakdownResponse {
  currency: Currency;
  start_date: string;
  end_date: string;
  months: MonthlyBreakdownPoint[];
}

export interface CategoryBudgetStatusItem {
  category_id: number;
  category_name: string;
  parent_id: number | null;
  icon: string | null;
  monthly_budget: string;
  actual_spent: string;
  remaining: string;
  utilization_pct: number | null;
  status: BudgetAlertLevel;
}

export interface BudgetStatusResponse {
  month: string;
  currency: Currency;
  total_budget: string;
  total_spent: string;
  total_remaining: string;
  items: CategoryBudgetStatusItem[];
}

export interface PacingDayPoint {
  day: number;
  current_cumulative: string;
  prior_cumulative: string;
}

export interface PacingResponse {
  currency: Currency;
  current_period_start: string;
  current_period_end: string;
  prior_period_start: string;
  prior_period_end: string;
  current_spend: string;
  prior_spend: string;
  delta_amount: string;
  delta_pct: number | null;
  daily_average_current: string;
  projected_month_end_spend: string;
  daily_series: PacingDayPoint[];
}

export interface RecurringCreateRequest {
  account_id: number;
  destination_account_id?: number | null;
  category_id?: number | null;
  name: string;
  expected_amount: string;
  transaction_type: TransactionType;
  frequency: RecurrenceFrequency;
  start_date: string;
  end_date?: string | null;
  next_due_date?: string | null;
  day_of_month?: number | null;
  day_of_week?: number | null;
  is_subscription: boolean;
  auto_post: boolean;
}

export interface RecurringUpdateRequest {
  account_id?: number;
  destination_account_id?: number | null;
  category_id?: number | null;
  name?: string;
  expected_amount?: string;
  transaction_type?: TransactionType;
  frequency?: RecurrenceFrequency;
  start_date?: string;
  end_date?: string | null;
  next_due_date?: string;
  day_of_month?: number | null;
  day_of_week?: number | null;
  is_subscription?: boolean;
  auto_post?: boolean;
  is_active?: boolean;
}

export interface RecurringResponse {
  id: number;
  account_id: number;
  destination_account_id: number | null;
  category_id: number | null;
  name: string;
  expected_amount: string;
  transaction_type: TransactionType;
  frequency: RecurrenceFrequency;
  start_date: string;
  end_date: string | null;
  next_due_date: string;
  day_of_month: number | null;
  day_of_week: number | null;
  is_subscription: boolean;
  auto_post: boolean;
  is_active: boolean;
  currency: Currency;
  monthly_equivalent_cost: string;
  annual_cost: string;
}

export interface RecurringPostNowRequest {
  amount_override?: string | null;
  transaction_date?: string | null;
  scheduled_date?: string | null;
  status?: TransactionStatus;
  notes?: string | null;
}

export interface RecurringSyncSummary {
  as_of_date: string;
  posted_count: number;
  skipped_count: number;
  created_transaction_ids: string[];
}

export interface UpcomingOccurrence {
  recurring_rule_id: number;
  name: string;
  account_id: number;
  account_name: string;
  currency: Currency;
  category_id: number | null;
  transaction_type: TransactionType;
  frequency: RecurrenceFrequency;
  expected_amount: string;
  scheduled_date: string;
  days_until_due: number;
  is_subscription: boolean;
  auto_post: boolean;
  is_renewal_alert: boolean;
}

export interface CreditCardCycleBill {
  cycle_status: 'closed' | 'open';
  statement_start_date: string;
  statement_close_date: string;
  payment_due_date: string;
  posted_charges: string;
  refunds_and_credits: string;
  payments_applied: string;
  upcoming_recurring_charges: string;
  statement_balance: string;
  projected_payment_amount: string;
}

export interface CreditCardBillProjection {
  account_id: number;
  account_name: string;
  currency: Currency;
  payment_account_id: number | null;
  payment_account_name: string | null;
  payment_strategy: PaymentStrategy;
  current_balance: string;
  credit_limit: string | null;
  utilization_pct: number | null;
  is_high_utilization: boolean;
  bills: CreditCardCycleBill[];
}

export type CashFlowEventType =
  | 'recurring_income'
  | 'recurring_expense'
  | 'recurring_transfer_in'
  | 'recurring_transfer_out'
  | 'credit_card_payment'
  | 'historical_income'
  | 'historical_expense'
  | 'historical_transfer_in'
  | 'historical_transfer_out'
  | 'pending_income'
  | 'pending_expense'
  | 'pending_transfer_in'
  | 'pending_transfer_out'
  | 'projected_interest';

export interface CashFlowEventItem {
  label: string;
  event_type: CashFlowEventType;
  amount: string;
  signed_delta: string;
  source_id: number;
}

export interface DailyCashFlowPoint {
  date: string;
  starting_balance: string;
  inflows: string;
  outflows: string;
  ending_balance: string;
  below_safety_buffer: boolean;
  below_zero: boolean;
  events: CashFlowEventItem[];
}

export interface CashFlowForecastResponse {
  account_id: number;
  account_name: string;
  currency: Currency;
  start_date: string;
  end_date: string;
  days: number;
  starting_available_balance: string;
  safety_buffer: string;
  min_projected_balance: string;
  min_projected_date: string;
  has_overdraft_risk: boolean;
  has_low_balance_risk: boolean;
  timeline: DailyCashFlowPoint[];
}

export interface AccountLiquiditySnapshot {
  account_id: number;
  account_name: string;
  account_type: AccountType;
  currency: Currency;
  current_balance: string;
  available_balance: string;
  safety_buffer: string;
}

export interface CurrencyLiquiditySummary {
  currency: Currency;
  total_liquid_cash: string;
  total_credit_card_debt: string;
  liability_30d: string;
  liability_90d: string;
  liability_365d: string;
  cash_ratio_30d: number | null;
  cash_ratio_90d: number | null;
  cash_ratio_365d: number | null;
  accounts: AccountLiquiditySnapshot[];
}

export interface LiquiditySummaryResponse {
  as_of_date: string;
  currencies: CurrencyLiquiditySummary[];
}

export interface LiquidCashTrendEvent {
  label: string;
  event_type: CashFlowEventType;
  amount: string;
  signed_delta: string;
  account_name: string | null;
}

export interface LiquidCashTrendPoint {
  date: string;
  ending_balance: string;
  inflows: string;
  outflows: string;
  net_delta: string;
  is_projected: boolean;
  below_safety_buffer: boolean;
  below_zero: boolean;
  events: LiquidCashTrendEvent[];
}

export interface LiquidCashTrendResponse {
  currency: Currency;
  as_of_date: string;
  start_date: string;
  end_date: string;
  past_days: number;
  future_days: number;
  current_liquid_cash: string;
  total_safety_buffer: string;
  min_projected_balance: string;
  min_projected_date: string;
  has_overdraft_risk: boolean;
  has_low_balance_risk: boolean;
  timeline: LiquidCashTrendPoint[];
}
