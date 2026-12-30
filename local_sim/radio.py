"""Reference ideal P2P link for Step 2, with a fixed one-tick delay."""
from collections import defaultdict

from .contracts import Delivery, Message, MessageKind, manhattan


class Mailbox:
    def __init__(self, robot_id):
        self.robot_id = robot_id
        self.latest = {}
        self.versions = {}

    def receive(self, delivery, tick):
        packet = delivery.message
        if delivery.receiver_id != self.robot_id or packet.sender_id == self.robot_id:
            return "wrong_receiver"
        if not packet.sent_tick < delivery.received_tick <= tick:
            return "not_delivered"
        if tick >= packet.expires_tick:
            return "expired"
        family = "motion" if packet.intent.kind == MessageKind.YIELD_REQUEST else "station"
        key = (packet.sender_id, family)
        if packet.sequence <= self.versions.get(key, 0):
            return "duplicate_or_old"
        self.versions[key] = packet.sequence
        if packet.intent.kind == MessageKind.CANCEL:
            self.latest.pop(key, None)
            return "cancelled"
        self.latest[key] = delivery
        return "accepted"

    def active(self, tick, limit):
        for sender, delivery in list(self.latest.items()):
            if tick >= delivery.message.expires_tick:
                del self.latest[sender]
        return tuple(sorted(self.latest.values(), key=lambda d: (-d.received_tick, d.message.sender_id))[:limit])


class Radio:
    def __init__(self, config):
        self.config = config
        self.pending = defaultdict(list)
        self.sequence = defaultdict(int)

    def send(self, world, sender, intent):
        if not self.config.messages_enabled:
            return ()
        if intent.kind == MessageKind.INTENT and (intent.station_id >= len(world.stations)
                                                   or intent.eta_tick < world.tick):
            raise ValueError("Message names an unknown station or a past ETA")
        self.sequence[sender] += 1
        packet = Message(sender, self.sequence[sender], world.tick,
                         world.tick + self.config.message_ttl, intent)
        origin = world.robots[sender].position
        peers = sorted((manhattan(origin, r.position), vid) for vid, r in world.robots.items()
                       if r.phase not in {"dead", "completed"} and vid != sender)
        deliveries = tuple(Delivery(vid, world.tick + 1, packet)
                           for distance, vid in peers[:self.config.max_neighbors]
                           if distance <= self.config.message_radius)
        self.pending[world.tick + 1].extend(deliveries)
        return deliveries

    def deliver(self, tick, mailboxes):
        ready = self.pending.pop(tick, [])
        return tuple((d, mailboxes[d.receiver_id].receive(d, tick))
                     for d in ready if d.receiver_id in mailboxes)
