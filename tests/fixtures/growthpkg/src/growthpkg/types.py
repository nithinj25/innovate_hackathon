class ParamType:
    def __init__(self):
        pass

    def convert(self, value):
        return value


class IntType(ParamType):
    def __init__(self, min=None, max=None, clamp=False, _secret=None):
        self.min = min

    def convert(self, value):
        return int(value)

    def shell_hint(self):
        return "int"


class FloatType(ParamType):
    def __init__(self, min=None, max=None, clamp=False, _secret=None):
        self.min = min

    def convert(self, value):
        return float(value)


class StrType(ParamType):
    def __init__(self, strip=False):
        self.strip = strip
