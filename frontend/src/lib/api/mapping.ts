import { apiRequest } from "./client";

export type CanonicalField =
  | "date"
  | "revenue"
  | "quantity"
  | "unit_price"
  | "order_id"
  | "product"
  | "category"
  | "region";

export type MappingConfidence = "high" | "medium" | "low" | "none";

export type ConfirmedMapping = Record<CanonicalField, string | null>;

export type MappingColumn = {
  name: string;
  position: number;
  inferred_type: string | null;
};

export type MappingSuggestion = {
  field: CanonicalField;
  suggested_column: string | null;
  confidence: MappingConfidence;
  reason: string;
};

export type ColumnMappingResponse = {
  dataset_id: string;
  schema_version: string;
  columns: MappingColumn[];
  suggestions: MappingSuggestion[];
  confirmed_mapping: ConfirmedMapping;
  confirmed_at: string | null;
};

export const CANONICAL_FIELDS: Array<{
  field: CanonicalField;
  label: string;
  requirement: "required" | "revenue_alternative" | "optional";
  standardType: string;
  help: string;
}> = [
  {
    field: "date",
    label: "Date",
    requirement: "required",
    standardType: "Date / timestamp",
    help: "The sale or order date used to build time series.",
  },
  {
    field: "revenue",
    label: "Revenue",
    requirement: "required",
    standardType: "Currency / number",
    help: "Total sale value. Use quantity × unit price instead when no total exists.",
  },
  {
    field: "quantity",
    label: "Quantity",
    requirement: "revenue_alternative",
    standardType: "Integer / number",
    help: "Units sold. Required when revenue is derived from quantity × unit price.",
  },
  {
    field: "unit_price",
    label: "Unit price",
    requirement: "revenue_alternative",
    standardType: "Currency / number",
    help: "Price per unit. Required when revenue is derived from quantity × unit price.",
  },
  {
    field: "order_id",
    label: "Order ID",
    requirement: "optional",
    standardType: "Text or integer key",
    help: "Distinct order key used for order count and average order value.",
  },
  {
    field: "product",
    label: "Product",
    requirement: "optional",
    standardType: "Text",
    help: "Product or item name used for grouped metrics.",
  },
  {
    field: "category",
    label: "Category",
    requirement: "optional",
    standardType: "Text",
    help: "Category or department used for grouped metrics.",
  },
  {
    field: "region",
    label: "Region",
    requirement: "optional",
    standardType: "Text",
    help: "Territory or market used for grouped metrics.",
  },
];

export function emptyMapping(): ConfirmedMapping {
  return {
    date: null,
    revenue: null,
    quantity: null,
    unit_price: null,
    order_id: null,
    product: null,
    category: null,
    region: null,
  };
}

export function getColumnMapping(
  accessToken: string,
  datasetId: string,
): Promise<ColumnMappingResponse> {
  return apiRequest<ColumnMappingResponse>(
    `/datasets/${encodeURIComponent(datasetId)}/column-mapping`,
    accessToken,
  );
}

export function confirmColumnMapping(
  accessToken: string,
  datasetId: string,
  mapping: ConfirmedMapping,
): Promise<ColumnMappingResponse> {
  return apiRequest<ColumnMappingResponse>(
    `/datasets/${encodeURIComponent(datasetId)}/column-mapping`,
    accessToken,
    { body: JSON.stringify({ mapping }), method: "PUT" },
  );
}
