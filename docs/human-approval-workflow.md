# Human approval workflow

The graph interrupts when it produces advisory recommendations. The API returns an approval record for each recommendation. A decision includes its exact version and checksum. Approve, reject or request revision, then explicitly resume the run. Approval decisions and expiry transitions append to the audit log.

Approval validates ownership, source, expiry and content integrity. Stock-related advice with a stale business date expires. Resume also checks fingerprints of operational evidence for approved replenishment, expiry and supplier reviews. Requesting revision records the decision. A new review can retrieve current facts and propose fresh advice. Concurrent transitions serialize on the run row. Operational mutation is outside the graph and approval path.
