"""Backend interface. A backend turns (system, user) prompts into raw text."""


class BackendError(Exception):
    """Operational failure (auth, network, rate limit exhausted). The CLI maps this to exit 2."""


class JudgeBackend:
    name = "base"
    model = ""

    def complete(self, system, user, *, temperature=0.0, repeat=0):
        raise NotImplementedError
