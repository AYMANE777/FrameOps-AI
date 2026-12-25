"""Runtime context and validated lessons, separate from development notes."""
import json


class MemoryContextSkill:
    def __init__(self, store):
        self.store = store

    def for_topic(self, topic):
        records = self.store.recall(topic, limit=5)
        return [{"kind": r["kind"], "subject": r["subject"], "summary": r["summary"]} for r in records]

    def checkpoint(self):
        return self.store.pending()


class SelfLearningSkill:
    def __init__(self, store):
        self.store = store

    def lessons(self, context):
        return [r for r in self.store.recall(context) if r["kind"] == "verified_lesson"]

    def record_tested_solution(self, subject, summary, test):
        # Persist only after the caller's actual verification succeeds.
        test()
        self.store.remember("verified_lesson", subject, summary, verified=True)

    def record_hypothesis(self, subject, summary):
        self.store.remember("hypothesis", subject, summary, verified=False)


def prompt_context(store, topic):
    return json.dumps(MemoryContextSkill(store).for_topic(topic), ensure_ascii=False)
