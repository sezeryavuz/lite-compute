// SPDX-License-Identifier: Apache-2.0
package catalog

import (
	"database/sql"

	. "github.com/sezeryavuz/lite-compute/internal/model"
)

// CheckProviderDebits checks the whole ledger, including records which a
// damaged time would omit from a rolling sum. Local studies are independent
// of this check. Only admissions and recovery controls require accounting.
// Inspect every cooldown before taking a maximum. Only the global pause
// and the approved provider can currently own a restriction.
//
// A positive old file debit can lack a dispatch time. The provider manager
// treats it conservatively. A separate dispatch record, if present, must
// identify a settled file and contain its canonical start in milliseconds.
func CheckProviderDebits(q interface{ QueryRow(string, ...any) *sql.Row }) error {
	var invalid bool
	err := q.QueryRow(`SELECT EXISTS (
 SELECT 1 FROM ledger
 WHERE time NOT BETWEEN 1 AND ? OR bytes NOT BETWEEN 0 AND ?
 OR id='' OR provider='' OR op='' OR state=''
 OR (op<>'file' AND bytes<>0)
 OR (op='file' AND state IN ('pending','uncertain') AND bytes=0)
 ) OR EXISTS (
 SELECT 1 FROM settings AS s LEFT JOIN ledger AS l ON l.id=substr(s.key,10)
 WHERE s.key GLOB 'dispatch:*' AND (
 l.id IS NULL OR l.op<>'file' OR l.bytes<=0 OR l.state IN ('pending','uncertain')
 OR CAST(CAST(s.value AS INTEGER) AS BLOB)<>s.value
 OR CAST(s.value AS INTEGER) NOT BETWEEN 1 AND l.time)
 ) OR EXISTS (
 SELECT 1 FROM cooldown WHERE bucket NOT IN ('*','zenodo') OR until_ms<1 OR strikes NOT BETWEEN 0 AND ?
 ) OR EXISTS (
 SELECT 1 FROM settings WHERE key GLOB 'feedback:*' AND key<>'feedback:zenodo'
 )`, LastProviderTime, MaxJSONInteger, MaxJSONInteger).Scan(&invalid)
	if err != nil || invalid {
		return ErrStorage
	}
	return nil
}
