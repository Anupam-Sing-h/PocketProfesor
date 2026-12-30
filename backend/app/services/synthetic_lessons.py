"""Source and answer keys for the two dummy lessons used in the protected pilot."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Topic:
    label: str
    main: str
    detail: str
    practice: str


@dataclass(frozen=True)
class Lesson:
    title: str
    pages: tuple[str, str]
    topics: tuple[Topic, Topic]
    relationship: str
    explanation: str
    questions: tuple[tuple[str, str, str, str, str], ...]
    recall: tuple[tuple[str, str], ...]


COORDINATES = Lesson(
    title="Coordinate garden",
    pages=(
        "The horizontal x-axis gives the first coordinate. To plot (3, 2), move three units right from the origin. "
        "The origin is (0, 0). A negative x-coordinate means moving left, and zero means no horizontal movement.",
        "The vertical y-axis gives the second coordinate. After moving right to x = 3, move two units up to reach (3, 2). "
        "A negative y-coordinate means moving down. The point (3, 0) stays on the horizontal axis.",
    ),
    topics=(
        Topic("Horizontal x-axis", "The first coordinate sets the horizontal position.",
              "A negative x moves left and x = 0 leaves the horizontal position unchanged.",
              "Start at (0, 0) and draw the horizontal move of three units right for (3, 2)."),
        Topic("Vertical y-axis", "The second coordinate sets the vertical position.",
              "A negative y moves down, and y = 0 leaves the point on the horizontal axis.",
              "Complete the path to (3, 2) by going two units up. Compare it with (3, 0), which stays on the x-axis."),
    ),
    relationship="sets position before the",
    explanation="Plot (3, 2) from (0, 0). Move three units right on x, then move two units up on y.",
    questions=(
        ("Which axis gives the first coordinate?", "Horizontal x-axis", "Vertical y-axis", "Both axes", "Neither axis"),
        ("What is the coordinate of the origin?", "(0, 0)", "(3, 2)", "(3, 0)", "(0, 2)"),
        ("What is the first move when plotting (3, 2)?", "Three units right", "Two units right",
         "Three units left", "Two units up"),
        ("What does a negative x-coordinate mean?", "Move left", "Move right", "Move up", "Move down"),
        ("Which coordinate controls the vertical move?", "The second coordinate", "The first coordinate",
         "The sum of the coordinates", "The horizontal position"),
        ("How do you finish plotting (3, 2) after reaching x = 3?", "Move two units up", "Move two units down",
         "Move three units right", "Stay on the horizontal axis"),
        ("Where does (3, 0) lie?", "On the horizontal axis", "On the vertical axis", "At the origin", "Above both axes"),
        ("What does a negative y-coordinate mean?", "Move down", "Move left", "Move right", "Move up"),
    ),
    recall=(
        ("What does x = 0 tell you about the horizontal move?", "There is no horizontal movement."),
        ("What is the full route from the origin to (3, 2)?", "Move three units right, then two units up."),
        ("How do (3, 0) and (3, 2) differ in vertical movement?", "(3, 0) stays on the axis. (3, 2) moves two units up."),
        ("Which coordinate is the same at (3, 0) and (3, 2)?", "Both have x = 3, so their horizontal position is the same."),
    ),
)


FILTERS = Lesson(
    title="Lumen filter practice",
    pages=(
        "At Lumen station, the coarse screen is first. It catches leaves and gravel before water reaches the sand bed. "
        "Operators remove the captured debris from the screen before restarting flow.",
        "The fine sand bed follows the coarse screen and catches smaller suspended particles. "
        "The upstream screen prevents large debris from clogging the sand bed. "
        "If leaves bypass the screen, stop the flow and check the screen before restarting.",
    ),
    topics=(
        Topic("Coarse screen", "The coarse screen catches leaves and gravel before water reaches the sand bed.",
              "Operators remove the debris from the screen before restarting flow.",
              "Draw the first stage and label where leaves and gravel are caught."),
        Topic("Fine sand bed", "The fine sand bed removes smaller suspended particles after the coarse screen.",
              "If leaves bypass the screen, stop the flow and inspect the screen before restarting.",
              "Add the fine sand bed after the screen. Explain why a screen that lets leaves through threatens the bed."),
    ),
    relationship="protects the",
    explanation="Water passes through the coarse screen first. The screen catches leaves and gravel so they cannot clog the downstream sand bed.",
    questions=(
        ("Which stage does water reach first at Lumen station?", "Coarse screen", "Fine sand bed", "Both together", "Neither stage"),
        ("What does the coarse screen catch?", "Leaves and gravel", "Only smaller suspended particles", "Only sand", "Nothing"),
        ("What do operators do with captured debris before restarting?", "Remove it from the screen",
         "Move it into the sand bed", "Leave it on the screen", "Push it through the screen"),
        ("Which stage follows the coarse screen?", "Fine sand bed", "Another coarse screen", "The first screen again", "No stage"),
        ("What does the sand bed catch?", "Smaller suspended particles", "Only leaves", "Only gravel", "Only the screen's debris"),
        ("How does the upstream screen protect the sand bed?", "It catches large debris that could clog the bed",
         "It sends large debris into the bed", "It replaces the bed", "It moves the bed upstream"),
        ("What is the first action if leaves bypass the screen?", "Stop the flow", "Restart the flow",
         "Remove the sand bed first", "Continue running unchanged"),
        ("What should be checked before restarting after leaves bypass the screen?", "The coarse screen",
         "Only the sand bed", "Neither filter", "Only the water downstream"),
    ),
    recall=(
        ("Which stage keeps gravel from reaching the sand bed?", "The upstream coarse screen."),
        ("Which stage is responsible for the smaller particles?", "The fine sand bed, after the coarse screen."),
        ("Why would reversing the stages undermine the stated design?", "Leaves and gravel would reach the sand bed before the screen could catch them."),
        ("What are the two steps after leaves bypass the screen?", "Stop the flow and check the coarse screen before restarting."),
    ),
)


LESSONS = (COORDINATES, FILTERS)
