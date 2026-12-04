// Shared ids from stella/CONTRACT.md. Keep this file in sync with the contract.

export const TODAY = '2026-12-05'; // case rule: use 5 December 2026 as "today"

export const VACCINES = [
  'influenza', 'covid19', 'tbe', 'herpes_zoster',
  'dtp', 'pneumococcal', 'meningococcal', 'rsv',
];

// Order in which result cards are shown.
export const STATUS_ORDER = { red: 0, green: 1, amber: 2, grey: 3 };

export const CANTONS = [
  'AG', 'AI', 'AR', 'BE', 'BL', 'BS', 'FR', 'GE', 'GL', 'GR', 'JU', 'LU', 'NE',
  'NW', 'OW', 'SG', 'SH', 'SO', 'SZ', 'TG', 'TI', 'UR', 'VD', 'VS', 'ZG', 'ZH',
];

// Source document ids → file names in GSK Data/.
export const DOCS = {
  PLAN: 'BAG_Schweizerischer_Impfplan_2026_DE',
  KLV: 'BAG_KLV_Art12a_Referenzdokument_Impfungen_2027-01-01',
  KLV_COMMENT: 'BAG_Kommentar_KLV_Aenderungen_2026-07-01_2027-01-01',
  RSV: 'BAG_Bulletin_2026_RSV_Impfempfehlung',
  CANTON: '02_Cantonal_table.xlsx',
};
