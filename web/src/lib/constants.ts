// Shared ids used by several screens.
import type { Vaccine } from '../api/contracts'

export const CANTONS = ['AG', 'AI', 'AR', 'BE', 'BL', 'BS', 'FR', 'GE', 'GL', 'GR', 'JU', 'LU', 'NE', 'NW',
  'OW', 'SG', 'SH', 'SO', 'SZ', 'TG', 'TI', 'UR', 'VD', 'VS', 'ZG', 'ZH']
export const VACCINES: Vaccine[] = ['influenza', 'covid19', 'tbe', 'herpes_zoster', 'dtp', 'pneumococcal', 'meningococcal', 'rsv']

/** Booklet reads below this confidence need the pharmacist's confirmation.
 * Mirrors engine/config.py MIN_READ_CONFIDENCE (tests/test_contracts.py checks they match). */
export const MIN_READ_CONFIDENCE = 0.8
