export type UserRole =
  | 'owner' | 'manager' | 'veterinarian' | 'nutritionist' | 'worker' | 'accountant';

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export type AnimalSex = 'female' | 'male';
export type AnimalStatus =
  | 'active' | 'lactating' | 'dry' | 'pregnant' | 'sold' | 'dead' | 'culled';

export interface Animal {
  id: number;
  tag_number: string;
  name: string | null;
  sex: AnimalSex;
  breed: string | null;
  date_of_birth: string | null;
  status: AnimalStatus;
  dam_id: number | null;
  sire_id: number | null;
  acquired_on: string | null;
  acquired_price: number | null;
  acquired_from: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export type Shift = 'morning' | 'midday' | 'evening';

export interface Milking {
  id: number;
  animal_id: number | null;
  milking_date: string;
  shift: Shift;
  volume_liters: number;
  fat_pct: number | null;
  notes: string | null;
  created_at: string;
}

export interface DailyMilkSummary {
  milking_date: string;
  morning_liters: number;
  midday_liters: number;
  evening_liters: number;
  total_liters: number;
}

export type InventoryCategory = 'feed' | 'supplies' | 'medicine' | 'chemicals' | 'other';
export type MovementDirection = 'in' | 'out';

export interface InventoryItem {
  id: number;
  name: string;
  category: InventoryCategory;
  unit: string;
  reorder_threshold: number | null;
  is_active: boolean;
  notes: string | null;
  current_stock: number;
  created_at: string;
  updated_at: string;
}

export interface InventoryMovement {
  id: number;
  item_id: number;
  direction: MovementDirection;
  quantity: number;
  unit_cost: number | null;
  movement_date: string;
  source_or_destination: string | null;
  reference: string | null;
  notes: string | null;
  created_at: string;
}

export type TxnDirection = 'purchase' | 'sale';

export interface Transaction {
  id: number;
  animal_id: number;
  direction: TxnDirection;
  transaction_date: string;
  counterparty: string;
  price: number;
  notes: string | null;
  created_at: string;
}

export type DeathDisposition = 'natural' | 'culled' | 'accident' | 'unknown';

export interface Death {
  id: number;
  animal_id: number;
  death_date: string;
  disposition: DeathDisposition;
  cause: string | null;
  notes: string | null;
  created_at: string;
}

export interface Birth {
  id: number;
  calf_id: number;
  dam_id: number;
  sire_id: number | null;
  birth_date: string;
  alive_at_birth: boolean;
  notes: string | null;
  created_at: string;
}

export type ImportJobStatus = 'pending' | 'running' | 'completed' | 'failed';
export type ImportJobType = 'animals';

export interface ImportOutcome {
  row_number: number;
  tag_number: string | null;
  action: 'create' | 'update' | 'skip' | 'error' | 'pending';
  errors: string[];
}

export interface ImportPreview {
  columns_detected: string[];
  columns_unknown: string[];
  total_rows: number;
  valid_rows: number;
  rows_with_errors: number;
  file_error: string | null;
  outcomes: ImportOutcome[];
}

export interface ImportSyncResult {
  total_rows: number;
  rows_created: number;
  rows_updated: number;
  rows_failed: number;
  columns_detected: string[];
  outcomes: ImportOutcome[];
}

export interface ImportJob {
  id: number;
  job_type: ImportJobType;
  status: ImportJobStatus;
  filename: string;
  content_type: string;
  total_rows: number | null;
  rows_created: number;
  rows_updated: number;
  rows_failed: number;
  result: ImportSyncResult | null;
  error_message: string | null;
  created_by_id: number | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export type ChangeSource =
  | 'manual' | 'import' | 'birth' | 'death' | 'sale' | 'purchase' | 'system';

export interface AnimalSnapshot {
  tag_number: string;
  name: string | null;
  sex: AnimalSex;
  breed: string | null;
  date_of_birth: string | null;
  status: AnimalStatus;
  dam_id: number | null;
  sire_id: number | null;
  acquired_on: string | null;
  acquired_price: number | null;
  acquired_from: string | null;
  notes: string | null;
}

export interface AnimalHistoryVersion extends AnimalSnapshot {
  version: number;
  valid_from: string;
  valid_to: string;
  change_source: ChangeSource;
  changed_by_id: number | null;
  changed_fields: string[];
}

export interface AnimalHistoryResponse {
  animal_id: number;
  current: AnimalSnapshot & { updated_at: string; updated_by_id: number | null };
  versions: AnimalHistoryVersion[];
}

// --- OCR ---

export type OCRDocumentType =
  | 'animal' | 'birth' | 'death' | 'transaction' | 'milking'
  | 'inventory_delivery' | 'inventory_item';

export interface OCRField {
  field_name: string;
  value: string | number | boolean | null;
  confidence: number;
  low_confidence: boolean;
  raw_text: string | null;
}

export interface OCRResult {
  scan_id: number;
  document_type: OCRDocumentType;
  engine_name: string;
  overall_confidence: number;
  raw_text: string;
  warnings: string[];
  fields: OCRField[];
}

// --- Vendors ---

export interface Vendor {
  id: number;
  name: string;
  email: string | null;
  phone: string | null;
  address: string | null;
  notes: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

// --- Document type catalogue ---

export type DocumentTypeKind = 'delivery_receipt' | 'invoice' | 'other';
export type FieldDataType = 'string' | 'number' | 'date' | 'bool';

export interface DocumentTypeField {
  id?: number;
  field_name: string;
  data_type: FieldDataType;
  is_required: boolean;
  synonyms: string[];
  display_order: number;
}

export interface DocumentTypeDef {
  id: number;
  code: string;
  label: string;
  kind: DocumentTypeKind;
  description: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  fields: DocumentTypeField[];
}

// --- Documents pipeline ---

export type DocumentStatus =
  | 'extracted' | 'matched' | 'approved' | 'paid' | 'rejected';

export interface DocumentLineItem {
  id: number;
  item_name: string;
  quantity: number | null;
  unit: string | null;
  unit_price: number | null;
  total: number | null;
}

export interface DocumentRecord {
  id: number;
  document_type_id: number;
  document_type_code: string;
  document_type_kind: DocumentTypeKind;
  vendor_id: number | null;
  vendor_name: string | null;
  document_date: string | null;
  reference_number: string | null;
  total_amount: number | null;
  storage_key: string;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  engine_name: string;
  overall_confidence: number;
  extracted_fields: Record<string, unknown>;
  warnings: string[];
  status: DocumentStatus;
  uploaded_by_id: number | null;
  uploaded_at: string;
  line_items: DocumentLineItem[];
}

export interface DocumentListEntry {
  id: number;
  document_type_code: string;
  document_type_kind: DocumentTypeKind;
  vendor_id: number | null;
  vendor_name: string | null;
  document_date: string | null;
  reference_number: string | null;
  total_amount: number | null;
  original_filename: string;
  overall_confidence: number;
  status: DocumentStatus;
  uploaded_at: string;
}

export type MatchType = 'auto' | 'manual';
export type ApprovalAction = 'approved' | 'rejected';

export interface DocumentMatch {
  id: number;
  delivery_receipt_id: number;
  invoice_id: number;
  match_type: MatchType;
  confidence: number;
  matched_by_id: number | null;
  matched_at: string;
  notes: string | null;
}

export interface MatchedPair {
  match: DocumentMatch;
  delivery_receipt: DocumentListEntry;
  invoice: DocumentListEntry;
}

export interface EventLogEntry {
  id: number;
  event_type: string;
  entity_type: string;
  entity_id: number;
  actor_user_id: number | null;
  actor_email: string | null;
  payload: Record<string, unknown>;
  occurred_at: string;
}
