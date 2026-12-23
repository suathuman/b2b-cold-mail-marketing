-- When the provider was called for this operation. Written by a connection of its own just before the call, so it is still there when the sending session ends without a result
-- (the provider hangs beyond its deadline, the worker dies). Emptied in the sending transaction as soon as the provider has answered.
-- Whoever holds the lock of the mailbox and finds another operation of it 'dispatched' with this mark knows: that send has started and nobody waits for its answer any more.
ALTER TABLE operations ADD COLUMN sending_since timestamptz;
