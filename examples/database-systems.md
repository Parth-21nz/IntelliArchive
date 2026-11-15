# Database Systems · Unit 2

## Relational foundations
A primary key uniquely identifies each row and cannot be null. A foreign key references a key in another table and enforces referential integrity. A candidate key is a minimal set of attributes that can uniquely identify a row. A composite key uses more than one attribute.

## Normalization
Normalization reduces redundancy and update anomalies by organizing relations according to functional dependencies. First normal form (1NF) requires atomic attribute values. Second normal form (2NF) requires 1NF and no partial dependency of a non-prime attribute on a candidate key. Third normal form (3NF) requires that for every non-trivial functional dependency X -> A, X is a superkey or A is a prime attribute. Boyce-Codd normal form (BCNF) requires every determinant in a non-trivial functional dependency to be a superkey. BCNF is stricter than 3NF; a BCNF decomposition can lose dependency preservation. Decomposition should be lossless so joining the decomposed relations reconstructs the original relation without spurious tuples.

## Transactions and ACID
A transaction is a logical unit of database work. Atomicity means all operations commit together or none do. Consistency means a transaction preserves defined database constraints. Isolation controls interference among concurrent transactions. Durability means committed changes survive failures. A dirty read observes another transaction's uncommitted writes. A non-repeatable read sees different values when reading the same row twice. A phantom read sees a changed set of matching rows after another transaction inserts or deletes rows. Serializable isolation provides behavior equivalent to a serial execution, with possible concurrency or retry costs.

## Indexes
A B+ tree index maintains sorted keys and supports equality and range queries. A hash index supports equality lookups but does not naturally support ordered range scans. Indexes accelerate reads at the cost of storage and extra work on inserts, updates, and deletes. A composite index's leading columns influence which queries it can efficiently serve. Query planners may choose a full table scan when many rows match a predicate.
