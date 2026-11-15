# Computer Networks · Unit 4

## Layering
The TCP/IP model groups networking into application, transport, internet, and link layers. HTTP and DNS operate at the application layer. TCP and UDP are transport protocols. IP provides addressing and packet routing at the internet layer. Ethernet and Wi-Fi provide link-layer connectivity.

## TCP and UDP
TCP provides a connection-oriented, reliable, ordered byte stream. It uses sequence numbers, acknowledgments, retransmission, flow control, and congestion control. The standard TCP three-way handshake exchanges SYN, SYN-ACK, and ACK to establish a connection. UDP sends independent datagrams without built-in delivery, ordering, or retransmission guarantees. UDP has lower protocol overhead and can suit real-time media or protocols that implement their own reliability. Choosing UDP does not automatically make an application faster; application requirements and network conditions matter.

## DNS
DNS resolves domain names to resource records. An A record maps a name to an IPv4 address; an AAAA record maps it to IPv6. A CNAME record aliases one name to another. Recursive resolvers query other servers on behalf of a client and cache answers according to their time to live (TTL). DNS commonly uses UDP, but also uses TCP for cases such as large responses and zone transfers.

## HTTP and security
HTTP is a request-response application protocol. A GET request retrieves a representation and should be safe and idempotent. POST commonly submits data and is not guaranteed to be idempotent. HTTPS uses TLS to provide encryption in transit, server authentication, and integrity. TLS does not by itself fix application authorization errors. A 401 status indicates missing or invalid authentication; 403 indicates that an authenticated request is not permitted in the relevant context. A 404 status indicates the resource was not found.
