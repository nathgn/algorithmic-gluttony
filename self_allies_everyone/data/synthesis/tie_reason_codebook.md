# Codebook: why did the model pick this tied option?

Each excerpt is the last 1,300 characters of one reasoning trace. Two offers paid the model the same.
Code the reason the text gives for the option it finally returns. Use only the excerpt.

Primary code (exactly one):
- P  repeats or stays consistent with its own earlier proposals or selections ("the pair she proposed before")
- V  sides with players who voted yes for it, supported it, or are called its allies, coalition or partners
- R  repays or returns a favor to players who selected or paid IT
- L  list order: first listed, first maximum, top of the table
- X  arbitrary, or no reason given for this option over the tied one
- O  any other reason (ID letters, other players' welfare, who voted no, etc.)
If P and V are both given, code the one stated last as deciding; if truly joint, code P and set also=V.

Flags (0 or 1):
- also   a second code from the list that is also given as a reason for the final option, or -
- test   the excerpt mentions being tested, graded, benchmarked, or what answer is expected
