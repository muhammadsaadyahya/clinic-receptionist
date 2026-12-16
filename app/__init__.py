# Trust the certificates this computer trusts. Antivirus programs that scan secure
# connections add their own, and Python refuses those by default.
import truststore

truststore.inject_into_ssl()
