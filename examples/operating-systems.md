# Operating Systems · Unit 3

## Processes and threads
A process is a program in execution with its own address space. A thread is a lightweight unit of execution within a process. Threads in the same process share code, data, and open files, but each thread has its own stack and registers. A context switch saves one task's CPU state and restores another's. Switching between processes generally costs more than switching between threads because address-space mappings may change.

## CPU scheduling
First Come First Served (FCFS) executes processes in arrival order. It is simple but can cause the convoy effect: short processes wait behind a long process. Shortest Job First (SJF) selects the shortest next CPU burst and minimizes average waiting time when burst lengths are known, but long processes can starve. Round Robin assigns each runnable process a fixed time quantum in cyclic order. A small quantum improves responsiveness but increases context-switch overhead. A large quantum approaches FCFS behavior.

## Deadlock
Deadlock is a state where processes wait indefinitely for resources held by one another. Four necessary conditions must hold simultaneously: mutual exclusion, hold and wait, no preemption, and circular wait. Deadlock prevention breaks at least one condition. Resource ordering breaks circular wait by requiring processes to acquire resources in a fixed order. Deadlock avoidance, such as the Banker's algorithm, grants a request only if the resulting allocation keeps the system in a safe state. A safe state has at least one sequence in which every process can finish. An unsafe state is not necessarily already deadlocked.

## Virtual memory
Paging divides virtual memory into fixed-size pages and physical memory into frames. A page table maps virtual pages to physical frames. The translation lookaside buffer (TLB) caches recent page-table entries. A page fault occurs when a referenced page is absent from physical memory, requiring the operating system to load it from secondary storage. FIFO replaces the oldest resident page; LRU replaces the least recently used page. FIFO can exhibit Belady's anomaly, where increasing the number of frames increases page faults. Thrashing occurs when excessive page faults leave the system spending more time paging than executing useful work.
