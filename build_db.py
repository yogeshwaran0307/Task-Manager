#!/usr/bin/env python3
"""
build_db.py
===========
Standalone script that creates db.sqlite3 with all Django tables
and pre-loads seed data. Run this WITHOUT activating venv/Django.

This script uses only Python's built-in sqlite3 module.
After running this, you still need to run the Django server normally.

Usage:
    python3 build_db.py
    (or: python build_db.py  on Windows)

It will create/overwrite db.sqlite3 in the same directory.
"""

import sqlite3
import hashlib
import os
import sys
from datetime import datetime, date, timedelta

DB_PATH = os.path.join(os.path.dirname(__file__), 'db.sqlite3')

# ── PBKDF2 password hashing (matches Django's default hasher) ─────────────────
import hmac
import base64
import struct
import hashlib as _hashlib


def make_password(raw_password):
    """Create a Django-compatible PBKDF2-SHA256 password hash."""
    import random
    import string
    salt = ''.join(random.choices(string.ascii_letters + string.digits, k=22))
    iterations = 600000
    dk = _hashlib.pbkdf2_hmac('sha256', raw_password.encode(), salt.encode(), iterations)
    hash_b64 = base64.b64encode(dk).decode('ascii')
    return f'pbkdf2_sha256${iterations}${salt}${hash_b64}'


def create_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.executescript("""
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=OFF;

-- ── Django built-in tables ───────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS "django_migrations" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "app" varchar(255) NOT NULL,
    "name" varchar(255) NOT NULL,
    "applied" datetime NOT NULL
);

CREATE TABLE IF NOT EXISTS "django_content_type" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "app_label" varchar(100) NOT NULL,
    "model" varchar(100) NOT NULL,
    UNIQUE ("app_label", "model")
);

CREATE TABLE IF NOT EXISTS "auth_permission" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "name" varchar(255) NOT NULL,
    "content_type_id" integer NOT NULL REFERENCES "django_content_type" ("id"),
    "codename" varchar(100) NOT NULL,
    UNIQUE ("content_type_id", "codename")
);

CREATE TABLE IF NOT EXISTS "auth_group" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "name" varchar(150) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS "auth_group_permissions" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "group_id" integer NOT NULL REFERENCES "auth_group" ("id"),
    "permission_id" integer NOT NULL REFERENCES "auth_permission" ("id"),
    UNIQUE ("group_id", "permission_id")
);

CREATE TABLE IF NOT EXISTS "auth_user" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "password" varchar(128) NOT NULL,
    "last_login" datetime NULL,
    "is_superuser" bool NOT NULL,
    "username" varchar(150) NOT NULL UNIQUE,
    "first_name" varchar(150) NOT NULL,
    "last_name" varchar(150) NOT NULL,
    "email" varchar(254) NOT NULL,
    "is_staff" bool NOT NULL,
    "is_active" bool NOT NULL,
    "date_joined" datetime NOT NULL
);

CREATE TABLE IF NOT EXISTS "auth_user_groups" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "user_id" integer NOT NULL REFERENCES "auth_user" ("id"),
    "group_id" integer NOT NULL REFERENCES "auth_group" ("id"),
    UNIQUE ("user_id", "group_id")
);

CREATE TABLE IF NOT EXISTS "auth_user_user_permissions" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "user_id" integer NOT NULL REFERENCES "auth_user" ("id"),
    "permission_id" integer NOT NULL REFERENCES "auth_permission" ("id"),
    UNIQUE ("user_id", "permission_id")
);

CREATE TABLE IF NOT EXISTS "django_admin_log" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "action_time" datetime NOT NULL,
    "object_id" text NULL,
    "object_repr" varchar(200) NOT NULL,
    "action_flag" smallint unsigned NOT NULL CHECK ("action_flag" >= 0),
    "change_message" text NOT NULL,
    "content_type_id" integer NULL REFERENCES "django_content_type" ("id"),
    "user_id" integer NOT NULL REFERENCES "auth_user" ("id")
);

CREATE TABLE IF NOT EXISTS "django_session" (
    "session_key" varchar(40) NOT NULL PRIMARY KEY,
    "session_data" text NOT NULL,
    "expire_date" datetime NOT NULL
);

-- ── App tables ───────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS "accounts_userprofile" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "role" varchar(20) NOT NULL DEFAULT 'employee',
    "avatar" varchar(100) NULL,
    "bio" text NOT NULL DEFAULT '',
    "phone" varchar(20) NOT NULL DEFAULT '',
    "department" varchar(100) NOT NULL DEFAULT '',
    "created_at" datetime NOT NULL,
    "updated_at" datetime NOT NULL,
    "is_deleted" bool NOT NULL DEFAULT 0,
    "user_id" integer NOT NULL UNIQUE REFERENCES "auth_user" ("id")
);

CREATE TABLE IF NOT EXISTS "projects_project" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "name" varchar(200) NOT NULL,
    "description" text NOT NULL DEFAULT '',
    "status" varchar(20) NOT NULL DEFAULT 'active',
    "priority" varchar(10) NOT NULL DEFAULT 'medium',
    "start_date" date NULL,
    "due_date" date NULL,
    "created_at" datetime NOT NULL,
    "updated_at" datetime NOT NULL,
    "is_deleted" bool NOT NULL DEFAULT 0,
    "deleted_at" datetime NULL,
    "owner_id" integer NOT NULL REFERENCES "auth_user" ("id")
);

CREATE TABLE IF NOT EXISTS "projects_projectmember" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "role" varchar(20) NOT NULL DEFAULT 'member',
    "joined_at" datetime NOT NULL,
    "project_id" integer NOT NULL REFERENCES "projects_project" ("id"),
    "user_id" integer NOT NULL REFERENCES "auth_user" ("id"),
    UNIQUE ("project_id", "user_id")
);

CREATE TABLE IF NOT EXISTS "tasks_task" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "title" varchar(300) NOT NULL,
    "description" text NOT NULL DEFAULT '',
    "status" varchar(20) NOT NULL DEFAULT 'todo',
    "priority" varchar(10) NOT NULL DEFAULT 'medium',
    "due_date" date NULL,
    "estimated_hours" decimal(6,1) NULL,
    "order" integer unsigned NOT NULL DEFAULT 0,
    "created_at" datetime NOT NULL,
    "updated_at" datetime NOT NULL,
    "is_deleted" bool NOT NULL DEFAULT 0,
    "deleted_at" datetime NULL,
    "project_id" integer NOT NULL REFERENCES "projects_project" ("id"),
    "created_by_id" integer NULL REFERENCES "auth_user" ("id")
);

CREATE TABLE IF NOT EXISTS "tasks_task_assignees" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "task_id" integer NOT NULL REFERENCES "tasks_task" ("id"),
    "user_id" integer NOT NULL REFERENCES "auth_user" ("id"),
    UNIQUE ("task_id", "user_id")
);

CREATE TABLE IF NOT EXISTS "tasks_subtask" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "title" varchar(300) NOT NULL,
    "is_completed" bool NOT NULL DEFAULT 0,
    "order" integer unsigned NOT NULL DEFAULT 0,
    "created_at" datetime NOT NULL,
    "completed_at" datetime NULL,
    "task_id" integer NOT NULL REFERENCES "tasks_task" ("id"),
    "completed_by_id" integer NULL REFERENCES "auth_user" ("id")
);

CREATE TABLE IF NOT EXISTS "tasks_taskcomment" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "content" text NOT NULL,
    "created_at" datetime NOT NULL,
    "updated_at" datetime NOT NULL,
    "is_edited" bool NOT NULL DEFAULT 0,
    "task_id" integer NOT NULL REFERENCES "tasks_task" ("id"),
    "author_id" integer NOT NULL REFERENCES "auth_user" ("id"),
    "parent_id" integer NULL REFERENCES "tasks_taskcomment" ("id")
);

CREATE TABLE IF NOT EXISTS "tasks_taskattachment" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "file" varchar(100) NOT NULL,
    "original_name" varchar(255) NOT NULL,
    "file_type" varchar(20) NOT NULL DEFAULT 'other',
    "file_size" integer unsigned NOT NULL DEFAULT 0,
    "uploaded_at" datetime NOT NULL,
    "task_id" integer NOT NULL REFERENCES "tasks_task" ("id"),
    "uploaded_by_id" integer NOT NULL REFERENCES "auth_user" ("id")
);

CREATE TABLE IF NOT EXISTS "messaging_directmessage" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "content" text NOT NULL,
    "is_read" bool NOT NULL DEFAULT 0,
    "created_at" datetime NOT NULL,
    "sender_id" integer NOT NULL REFERENCES "auth_user" ("id"),
    "recipient_id" integer NOT NULL REFERENCES "auth_user" ("id")
);

CREATE TABLE IF NOT EXISTS "messaging_teamchannel" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "name" varchar(100) NOT NULL,
    "description" text NOT NULL DEFAULT '',
    "created_at" datetime NOT NULL,
    "created_by_id" integer NULL REFERENCES "auth_user" ("id")
);

CREATE TABLE IF NOT EXISTS "messaging_teamchannel_members" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "teamchannel_id" integer NOT NULL REFERENCES "messaging_teamchannel" ("id"),
    "user_id" integer NOT NULL REFERENCES "auth_user" ("id"),
    UNIQUE ("teamchannel_id", "user_id")
);

CREATE TABLE IF NOT EXISTS "messaging_channelmessage" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "content" text NOT NULL,
    "created_at" datetime NOT NULL,
    "updated_at" datetime NOT NULL,
    "channel_id" integer NOT NULL REFERENCES "messaging_teamchannel" ("id"),
    "author_id" integer NOT NULL REFERENCES "auth_user" ("id")
);

CREATE TABLE IF NOT EXISTS "messaging_channelmessageread" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "read_at" datetime NOT NULL,
    "user_id" integer NOT NULL REFERENCES "auth_user" ("id"),
    "message_id" integer NOT NULL REFERENCES "messaging_channelmessage" ("id"),
    UNIQUE ("user_id", "message_id")
);

CREATE TABLE IF NOT EXISTS "activity_activitylog" (
    "id" integer NOT NULL PRIMARY KEY AUTOINCREMENT,
    "action" varchar(20) NOT NULL,
    "description" text NOT NULL,
    "object_id" integer NULL,
    "ip_address" char(39) NULL,
    "user_agent" varchar(500) NOT NULL DEFAULT '',
    "timestamp" datetime NOT NULL,
    "content_type_id" integer NULL REFERENCES "django_content_type" ("id"),
    "user_id" integer NULL REFERENCES "auth_user" ("id")
);
""")

    now = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
    today = date.today()

    # ── Content Types ────────────────────────────────────────────────────────────
    content_types = [
        ('admin', 'logentry'), ('auth', 'permission'), ('auth', 'group'), ('auth', 'user'),
        ('contenttypes', 'contenttype'), ('sessions', 'session'),
        ('accounts', 'userprofile'), ('projects', 'project'), ('projects', 'projectmember'),
        ('tasks', 'task'), ('tasks', 'subtask'), ('tasks', 'taskcomment'), ('tasks', 'taskattachment'),
        ('messaging', 'directmessage'), ('messaging', 'teamchannel'), ('messaging', 'channelmessage'),
        ('activity', 'activitylog'),
    ]
    for app, model in content_types:
        cur.execute("INSERT OR IGNORE INTO django_content_type (app_label, model) VALUES (?,?)", (app, model))

    # ── Migration log ────────────────────────────────────────────────────────────
    migrations = [
        ('accounts', '0001_initial'), ('projects', '0001_initial'),
        ('tasks', '0001_initial'), ('messaging', '0001_initial'), ('activity', '0001_initial'),
        ('admin', '0001_initial'), ('admin', '0002_logentry_remove_auto_add'),
        ('admin', '0003_logentry_add_action_flag_choices'),
        ('auth', '0001_initial'), ('auth', '0002_alter_permission_name_max_length'),
        ('auth', '0003_alter_user_email_max_length'), ('auth', '0004_alter_user_username_opts'),
        ('auth', '0005_alter_user_last_login_null'), ('auth', '0006_require_contenttypes_0002'),
        ('auth', '0007_alter_validators_add_error_messages'), ('auth', '0008_alter_user_username_max_length'),
        ('auth', '0009_alter_user_last_name_max_length'), ('auth', '0010_alter_group_name_max_length'),
        ('auth', '0011_update_proxy_permissions'), ('auth', '0012_alter_user_first_name_max_length'),
        ('contenttypes', '0001_initial'), ('contenttypes', '0002_remove_content_type_name'),
        ('sessions', '0001_initial'),
    ]
    for app, name in migrations:
        cur.execute("INSERT OR IGNORE INTO django_migrations (app, name, applied) VALUES (?,?,?)", (app, name, now))

    # ── Users ────────────────────────────────────────────────────────────────────
    users = [
        # (username, first, last, email, is_superuser, is_staff, password)
        ('admin',     'Alex',   'Admin',   'admin@smarttask.dev',    1, 1, make_password('Admin@123')),
        ('manager1',  'Morgan', 'Smith',   'manager@smarttask.dev',  0, 0, make_password('Manager@123')),
        ('employee1', 'Emily',  'Chen',    'emily@smarttask.dev',    0, 0, make_password('Employee@123')),
        ('devlead',   'David',  'Kumar',   'david@smarttask.dev',    0, 0, make_password('DevLead@123')),
        ('designer1', 'Sara',   'Johnson', 'sara@smarttask.dev',     0, 0, make_password('Designer@123')),
    ]
    user_ids = {}
    for u in users:
        cur.execute("""
            INSERT OR IGNORE INTO auth_user
            (username, first_name, last_name, email, is_superuser, is_staff, is_active, password, date_joined, last_login)
            VALUES (?,?,?,?,?,?,1,?,?,?)
        """, (u[0], u[1], u[2], u[3], u[4], u[5], u[6], now, now))
    for u in users:
        row = cur.execute("SELECT id FROM auth_user WHERE username=?", (u[0],)).fetchone()
        user_ids[u[0]] = row[0]

    # ── User Profiles ────────────────────────────────────────────────────────────
    profiles = [
        ('admin',     'admin',    'IT Department',       'System administrator with full access.'),
        ('manager1',  'manager',  'Product Management',  'Product manager overseeing all sprints.'),
        ('employee1', 'employee', 'Engineering',         'Full-stack developer.'),
        ('devlead',   'employee', 'Engineering',         'Senior developer and tech lead.'),
        ('designer1', 'employee', 'Design',              'UI/UX designer and frontend specialist.'),
    ]
    for username, role, dept, bio in profiles:
        uid = user_ids[username]
        cur.execute("""
            INSERT OR IGNORE INTO accounts_userprofile (user_id, role, department, bio, created_at, updated_at)
            VALUES (?,?,?,?,?,?)
        """, (uid, role, dept, bio, now, now))

    # ── Projects ────────────────────────────────────────────────────────────────
    tomorrow_30 = (today + timedelta(days=30)).isoformat()
    tomorrow_60 = (today + timedelta(days=60)).isoformat()
    today_str = today.isoformat()
    yesterday = (today - timedelta(days=5)).isoformat()

    projects_data = [
        ('E-Commerce Platform Redesign',
         'Complete overhaul of the customer-facing e-commerce platform with new UX, performance improvements, and mobile optimization.',
         'active', 'high', today_str, tomorrow_60, user_ids['manager1']),
        ('Internal HR Portal',
         'Build a self-service HR portal for employees to manage leave, payroll, and performance reviews.',
         'active', 'medium', today_str, tomorrow_30, user_ids['manager1']),
    ]
    project_ids = []
    for p in projects_data:
        cur.execute("""
            INSERT INTO projects_project (name, description, status, priority, start_date, due_date, created_at, updated_at, owner_id)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (*p, now, now))
        project_ids.append(cur.lastrowid)

    # ── Project Members ──────────────────────────────────────────────────────────
    for pid in project_ids:
        for username, role in [('manager1','owner'),('employee1','member'),('devlead','member'),('designer1','member')]:
            cur.execute("INSERT OR IGNORE INTO projects_projectmember (project_id, user_id, role, joined_at) VALUES (?,?,?,?)",
                        (pid, user_ids[username], role, now))
    # Admin on both projects
    for pid in project_ids:
        cur.execute("INSERT OR IGNORE INTO projects_projectmember (project_id, user_id, role, joined_at) VALUES (?,?,?,?)",
                    (pid, user_ids['admin'], 'viewer', now))

    # ── Tasks ────────────────────────────────────────────────────────────────────
    due_near = (today + timedelta(days=3)).isoformat()
    due_mid  = (today + timedelta(days=14)).isoformat()
    due_far  = (today + timedelta(days=28)).isoformat()

    tasks_data = [
        # Project 1
        (project_ids[0], 'Design new homepage hero section',
         'Create a compelling hero section with animated elements and clear CTA.',
         'todo', 'high', due_near, 8.0, user_ids['manager1'], 0),
        (project_ids[0], 'Implement product search with filters',
         'Add full-text search with faceted filters for category, price, rating, and availability.',
         'in_progress', 'urgent', due_near, 16.0, user_ids['manager1'], 1),
        (project_ids[0], 'Mobile responsive CSS overhaul',
         'Convert all legacy fixed-width layouts to responsive flexbox/grid.',
         'in_progress', 'high', due_mid, 12.0, user_ids['devlead'], 2),
        (project_ids[0], 'Checkout flow A/B testing setup',
         'Set up A/B test for single-page vs multi-step checkout.',
         'completed', 'medium', yesterday, 6.0, user_ids['manager1'], 3),

        # Project 2
        (project_ids[1], 'Leave request management module',
         'Build UI and API for employees to submit, track, and manage leave requests.',
         'in_review', 'high', due_mid, 20.0, user_ids['manager1'], 0),
        (project_ids[1], 'Payroll dashboard integration',
         'Integrate with existing payroll system API to display salary slips.',
         'todo', 'medium', due_far, 10.0, user_ids['devlead'], 1),
    ]
    task_ids = []
    for t in tasks_data:
        project_id, title, desc, status, priority, due_date, est_h, created_by, order = t
        cur.execute("""
            INSERT INTO tasks_task (project_id, title, description, status, priority, due_date,
            estimated_hours, created_by_id, "order", created_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, (project_id, title, desc, status, priority, due_date, est_h, created_by, order, now, now))
        task_ids.append(cur.lastrowid)

    # ── Task Assignees ────────────────────────────────────────────────────────────
    assignee_map = [
        (task_ids[0], [user_ids['designer1']]),
        (task_ids[1], [user_ids['devlead'], user_ids['employee1']]),
        (task_ids[2], [user_ids['devlead']]),
        (task_ids[3], [user_ids['employee1'], user_ids['designer1']]),
        (task_ids[4], [user_ids['employee1'], user_ids['devlead']]),
        (task_ids[5], [user_ids['devlead']]),
    ]
    for task_id, assignee_list in assignee_map:
        for uid in assignee_list:
            cur.execute("INSERT OR IGNORE INTO tasks_task_assignees (task_id, user_id) VALUES (?,?)", (task_id, uid))

    # ── Subtasks ─────────────────────────────────────────────────────────────────
    subtasks = [
        (task_ids[1], 'Set up Elasticsearch index', True, 0),
        (task_ids[1], 'Build search query parser', True, 1),
        (task_ids[1], 'Implement filter UI components', False, 2),
        (task_ids[1], 'Add pagination and sorting', False, 3),
        (task_ids[4], 'Design leave request form', True, 0),
        (task_ids[4], 'Backend API endpoints', True, 1),
        (task_ids[4], 'Manager approval workflow', False, 2),
    ]
    for task_id, title, done, order in subtasks:
        completed_at = now if done else None
        completed_by = user_ids['devlead'] if done else None
        cur.execute("""
            INSERT INTO tasks_subtask (task_id, title, is_completed, "order", created_at, completed_at, completed_by_id)
            VALUES (?,?,?,?,?,?,?)
        """, (task_id, title, 1 if done else 0, order, now, completed_at, completed_by))

    # ── Comments ─────────────────────────────────────────────────────────────────
    comments = [
        (task_ids[1], user_ids['devlead'], 'I\'ve set up the Elasticsearch cluster on staging. Ready for integration.'),
        (task_ids[1], user_ids['employee1'], 'The search query parser is done and unit-tested. Moving to filters next.'),
        (task_ids[4], user_ids['employee1'], 'Leave form design is complete. See Figma link in the task description.'),
        (task_ids[4], user_ids['manager1'], 'Looks great! Please make sure the approval email template is included.'),
    ]
    for task_id, author_id, content in comments:
        cur.execute("""
            INSERT INTO tasks_taskcomment (task_id, author_id, content, created_at, updated_at)
            VALUES (?,?,?,?,?)
        """, (task_id, author_id, content, now, now))

    # ── Messaging ────────────────────────────────────────────────────────────────
    # DMs
    dms = [
        (user_ids['manager1'], user_ids['devlead'], 'Hey David, can you review the search PR when you get a chance?'),
        (user_ids['devlead'], user_ids['manager1'], 'Sure, I\'ll take a look this afternoon!'),
        (user_ids['manager1'], user_ids['employee1'], 'Emily, the leave module is looking great. Nice work!'),
    ]
    for sender_id, recipient_id, content in dms:
        cur.execute("INSERT INTO messaging_directmessage (sender_id, recipient_id, content, is_read, created_at) VALUES (?,?,?,1,?)",
                    (sender_id, recipient_id, content, now))

    # Team channel
    cur.execute("INSERT INTO messaging_teamchannel (name, description, created_by_id, created_at) VALUES (?,?,?,?)",
                ('general', 'General team announcements and discussions', user_ids['admin'], now))
    channel_id = cur.lastrowid
    for uname in ['admin', 'manager1', 'employee1', 'devlead', 'designer1']:
        cur.execute("INSERT OR IGNORE INTO messaging_teamchannel_members (teamchannel_id, user_id) VALUES (?,?)",
                    (channel_id, user_ids[uname]))
    channel_msgs = [
        (user_ids['admin'], 'Welcome to SmartTask! 🎉 This is your team workspace.'),
        (user_ids['manager1'], 'Thanks everyone for joining. Let\'s have a great sprint!'),
        (user_ids['employee1'], 'Excited to be here. Ready to ship some features! 🚀'),
    ]
    for author_id, content in channel_msgs:
        cur.execute("INSERT INTO messaging_channelmessage (channel_id, author_id, content, created_at, updated_at) VALUES (?,?,?,?,?)",
                    (channel_id, author_id, content, now, now))

    # ── Activity Logs ────────────────────────────────────────────────────────────
    logs = [
        (user_ids['admin'],     'login',   'User admin logged in'),
        (user_ids['manager1'],  'create',  'Created project "E-Commerce Platform Redesign"'),
        (user_ids['manager1'],  'create',  'Created project "Internal HR Portal"'),
        (user_ids['devlead'],   'create',  'Created task "Implement product search with filters"'),
        (user_ids['employee1'], 'update',  'Updated task status: Leave request management module'),
        (user_ids['designer1'], 'comment', 'Commented on task "Design new homepage hero section"'),
        (user_ids['manager1'],  'login',   'User manager1 logged in'),
        (user_ids['employee1'], 'login',   'User employee1 logged in'),
    ]
    for user_id, action, desc in logs:
        cur.execute("""
            INSERT INTO activity_activitylog (user_id, action, description, timestamp)
            VALUES (?,?,?,?)
        """, (user_id, action, desc, now))

    conn.commit()
    conn.close()
    print(f"✅ Database created successfully: {DB_PATH}")
    print("   Users created:")
    print("   • admin / Admin@123        (Admin)")
    print("   • manager1 / Manager@123   (Manager)")
    print("   • employee1 / Employee@123 (Employee)")
    print("   • devlead / DevLead@123    (Employee/Dev Lead)")
    print("   • designer1 / Designer@123 (Employee/Designer)")
    print("   Projects: 2  |  Tasks: 6  |  Subtasks: 7")


if __name__ == '__main__':
    create_db()
