# Sample replay files

These files are synthetic. They were generated for Kaalchakra in the column
layouts of two public research datasets so the mappings in `mappings/` can be
tried without downloading anything. No row comes from the real datasets.

| File | Layout | Mapping |
| --- | --- | --- |
| cert_logon.csv | CERT Insider Threat r4.2 logon.csv | cert_logon |
| cert_device.csv | CERT Insider Threat r4.2 device.csv | cert_device |
| cert_http.csv | CERT Insider Threat r4.2 http.csv | cert_http |
| lanl_auth.txt | LANL 2015 auth.txt | lanl_auth |
| lanl_flows.txt | LANL 2015 flows.txt | lanl_flows |
| native.jsonl | Kaalchakra event fields | native |

cert_logon.csv ends with one malformed row to show rejection reporting.
Logoff, Disconnect and non-LogOn rows are skipped by design.

The real datasets are distributed by their owners under their own terms:
the CERT Insider Threat Test Dataset by Carnegie Mellon University's Software
Engineering Institute, and the LANL Comprehensive, Multi-Source Cyber-Security
Events dataset by Los Alamos National Laboratory. Download them from those
sources and check their terms before use.
