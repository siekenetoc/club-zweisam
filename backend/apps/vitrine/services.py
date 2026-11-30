from apps.vitrine.models import SOURCE_MATCH, Commonality


def record_commonality(*, clubroom, source_type, source_id, category):
    return Commonality.objects.get_or_create(
        clubroom=clubroom,
        source_type=source_type,
        source_id=source_id,
        defaults={"category": category},
    )


def record_match_commonality(*, match):
    answers = {
        answer.user_id: answer.answer
        for answer in match.round.answers.filter(question=match.question)
    }
    commonality, _ = Commonality.objects.update_or_create(
        clubroom=match.round.clubroom,
        source_type=SOURCE_MATCH,
        source_id=match.pk,
        defaults={
            "category": match.question.deck.title,
            "answer_a": answers.get(match.user_a_id, ""),
            "answer_b": answers.get(match.user_b_id, ""),
        },
    )
    return commonality
