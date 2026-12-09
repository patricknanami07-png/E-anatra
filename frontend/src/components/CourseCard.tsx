import { Link } from "react-router-dom";

import { formatDuration, formatPrice, levelLabel } from "../lib/format";
import type { CourseCard as Course } from "../lib/types";
import { Badge } from "./ui";

export default function CourseCard({ course }: { course: Course }) {
  return (
    <Link to={`/formations/${course.slug}`} className="card group flex h-full flex-col overflow-hidden transition hover:-translate-y-0.5 hover:shadow-md">
      {course.cover ? (
        <img src={course.cover} alt="" loading="lazy" className="aspect-video w-full object-cover" />
      ) : (
        <div className="flex aspect-video w-full items-center justify-center bg-gradient-to-br from-brand to-brand-dark text-4xl text-white/90" aria-hidden>
          🎓
        </div>
      )}
      <div className="flex flex-1 flex-col p-4">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          {course.is_premium ? <Badge tone="purple">Premium</Badge> : <Badge tone="green">Gratuit</Badge>}
          <Badge>{levelLabel(course.level)}</Badge>
          {course.is_enrolled && <Badge tone="brand">Inscrit</Badge>}
        </div>
        <h3 className="font-semibold text-slate-900 group-hover:text-brand">{course.title}</h3>
        <p className="mt-1 line-clamp-2 text-sm text-slate-600">{course.summary}</p>
        <p className="mt-3 text-xs text-slate-500">
          {course.school.name} · {course.lessons_count} leçon{course.lessons_count > 1 ? "s" : ""}
          {course.duration_minutes ? ` · ${formatDuration(course.duration_minutes)}` : ""}
        </p>
        <div className="mt-auto flex items-center justify-between pt-3 text-sm">
          <span className="text-slate-500">{course.instructor.full_name}</span>
          {course.is_premium && <span className="font-semibold text-slate-900">{formatPrice(course.price, course.currency)}</span>}
        </div>
      </div>
    </Link>
  );
}
