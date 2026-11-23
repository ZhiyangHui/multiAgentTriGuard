# Stage state changes and their corresponding events in the caller's transaction.
from sqlalchemy import select, update

from backend.app.domain.tasks import Status, validate_transition
from backend.app.persistence.models.task import Event, Task, now


class TaskRepository:
    """封装任务存储；事务由调用方提交，状态与事件一起生效。

    Encapsulate task storage; callers commit state changes and events in one transaction.
    """

    def __init__(self, session):
        """复用调用方会话，使多个操作可以放在同一事务内。

        Use the caller-owned session so related operations share a transaction.
        """
        self.session = session

    def add_event(self, task, kind, payload):
        """推进任务事件序号并登记事件，尚不提交事务。

        Advance the task sequence and stage an event without committing.
        """
        task.event_sequence += 1
        self.session.add(
            Event(task_id=task.id, sequence=task.event_sequence, kind=kind, payload=payload)
        )

    def create(self, owner, data):
        """创建任务并登记排队事件，刷新后即可使用任务编号。

        Create a task and queue event, flushing to make the task ID available.
        """
        task = Task(owner=owner, **data.model_dump())
        self.session.add(task)
        self.session.flush()
        self.add_event(task, "task.queued", {"status": "queued"})
        return task

    def get(self, task_id, owner=None):
        """按编号查询任务，可附加主体过滤来限制可见范围。

        Find a task by ID, optionally restricting access to an owner.
        """
        query = select(Task).where(Task.id == task_id)
        if owner is not None:
            query = query.where(Task.owner == owner)
        return self.session.scalar(query)

    def list(self, owner, limit=50):
        """返回指定主体最近的有限数量任务。

        Return a bounded list of recent tasks for the specified owner.
        """
        return list(
            self.session.scalars(
                select(Task)
                .where(Task.owner == owner)
                .order_by(Task.created_at.desc())
                .limit(limit)
            )
        )

    def events(self, task_id, after=0):
        """按序读取游标之后的事件，限制批量大小以控制内存使用。

        Read a bounded, ordered batch of events after the cursor.
        """
        return list(
            self.session.scalars(
                select(Event)
                .where(Event.task_id == task_id, Event.sequence > after)
                .order_by(Event.sequence)
                .limit(100)
            )
        )

    def transition(self, task_id, before, after, result=None, error_code=None):
        """仅在旧状态匹配时更新任务；竞争失败返回 False，不追加事件。

        Update only when the expected state matches; return False without an event on contention.
        """
        validate_transition(Status(before), Status(after))
        # 把旧状态写进更新条件，避免两个 Worker 同时领取或覆盖取消结果。
        # Match the previous state in SQL to prevent duplicate claims and overwriting cancellation.
        changed = self.session.execute(
            update(Task)
            .where(Task.id == task_id, Task.status == before)
            .values(status=after, updated_at=now(), result=result, error_code=error_code)
            .execution_options(synchronize_session=False)
        ).rowcount
        if not changed:
            return False
        # 更新绕过了 ORM 的对象同步，先清除缓存再读取新状态并登记事件。
        # Expire cached objects after the conditional SQL update before recording its event.
        self.session.expire_all()
        task = self.get(task_id)
        self.add_event(task, f"task.{after}", {"status": str(after), "error_code": error_code})
        return True

    def record_monitor(self, task_id, payload):
        """在运行状态内原子分配事件序号，取消后停止产生新操作。 / Allocate event sequence atomically while running; stop new work after cancellation."""
        sequence = self.session.scalar(
            update(Task)
            .where(Task.id == task_id, Task.status == Status.RUNNING)
            .values(event_sequence=Task.event_sequence + 1, updated_at=now())
            .returning(Task.event_sequence)
            .execution_options(synchronize_session=False)
        )
        # A concurrent cancellation may have already moved the task out of RUNNING.
        if sequence is None:
            return False
        self.session.add(
            Event(task_id=task_id, sequence=sequence, kind="monitor.record", payload=payload)
        )
        return True
